#!/usr/bin/env python3
"""MultiKVM web server: login, video proxy and input forwarding."""
import argparse
import asyncio
import getpass
import hashlib
import hmac
import json
import logging
import os
import secrets
import ssl
import sys
import time
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
# Installed, kvmproto.py sits next to this file; in the repository it is in tools/.
sys.path.append(str(HERE.parent / "tools"))

import kvmproto as p  # noqa: E402
from link import Link  # noqa: E402
from video import Video  # noqa: E402

log = logging.getLogger("kvmd")
COOKIE = "multikvm"
SESSION_SECONDS = 12 * 3600
# Drop all held keys if a browser holding some goes silent this long.
HELD_TIMEOUT = 1.0
SWITCHES = {"power": (0, 200), "reset": (1, 200), "forceoff": (0, 5000)}


def hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}:{digest.hex()}"


def check_password(password, stored):
    salt = bytes.fromhex(stored.split(":")[0])
    return hmac.compare_digest(hash_password(password, salt), stored)


class Target:
    def __init__(self, config, run_dir, binary):
        self.id = config["id"]
        self.name = config.get("name", self.id)
        self.link = Link(config["serial"])
        self.video = Video(config, run_dir, binary)


def same_origin(request):
    origin = request.headers.get("Origin")
    return origin is not None and urlsplit(origin).netloc == request.host


def logged_in(request):
    expiry = request.app["sessions"].get(request.cookies.get(COOKIE))
    return expiry is not None and expiry > time.time()


@web.middleware
async def require_login(request, handler):
    public = request.path in ("/login", "/login.html", "/style.css")
    if not public and not logged_in(request):
        if request.path == "/":
            raise web.HTTPFound("/login.html")
        raise web.HTTPUnauthorized()
    response = await handler(request)
    if not response.prepared:
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "DENY"
    return response


async def login(request):
    if not same_origin(request):
        raise web.HTTPForbidden()
    form = await request.post()
    async with request.app["login_lock"]:  # one guess at a time
        ok = check_password(str(form.get("password", "")), request.app["password"])
        if not ok:
            await asyncio.sleep(1)
    if not ok:
        raise web.HTTPFound("/login.html?failed")
    token = secrets.token_urlsafe(32)
    request.app["sessions"][token] = time.time() + SESSION_SECONDS
    response = web.HTTPFound("/")
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
                        samesite="Strict", secure=request.secure)
    raise response


def get_target(request):
    target = request.app["targets"].get(request.match_info["id"])
    if target is None:
        raise web.HTTPNotFound()
    return target


async def targets(request):
    return web.json_response(
        [{"id": t.id, "name": t.name, **t.link.status()}
         for t in request.app["targets"].values()])


async def snapshot(request):
    target = get_target(request)
    try:
        connector, base = await target.video.acquire()
    except (OSError, RuntimeError) as error:
        raise web.HTTPServiceUnavailable(text=str(error))
    try:
        timeout = aiohttp.ClientTimeout(total=10)
        async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
            async with session.get(f"{base}/snapshot") as upstream:
                if upstream.status != 200:
                    raise web.HTTPBadGateway()
                return web.Response(body=await upstream.read(), content_type="image/jpeg")
    except (aiohttp.ClientError, asyncio.TimeoutError):
        raise web.HTTPBadGateway()
    finally:
        target.video.release()


async def get_macros(request):
    try:
        macros = json.loads(request.app["macro_file"].read_text(encoding="utf-8"))
    except FileNotFoundError:
        macros = []
    return web.json_response(macros)


async def put_macros(request):
    """Replace the whole list; it is short and shared by every browser."""
    if not same_origin(request):
        raise web.HTTPForbidden()
    try:
        macros = [{"name": str(m["name"]).strip(), "steps": str(m["steps"])}
                  for m in await request.json()]
    except (KeyError, TypeError, ValueError):
        raise web.HTTPBadRequest()
    if len(macros) > 100 or any(not 0 < len(m["name"]) <= 40 or len(m["steps"]) > 4000
                                for m in macros):
        raise web.HTTPBadRequest()
    path = request.app["macro_file"]
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(macros), encoding="utf-8")
    temporary.replace(path)  # never leaves a half written file
    return web.json_response(macros)


def read_settings(path):
    """Read simple KEY=value lines; a missing file is the same as an empty one."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    return dict(line.split("=", 1) for line in text.splitlines()
                if "=" in line and not line.startswith("#"))


async def get_update(request):
    paths = request.app["update"]
    repo = read_settings(paths["conf"]).get("REPO", "").strip(" \"'")
    status = read_settings(paths["status"])
    try:
        commit, _, date = paths["version"].read_text().strip().partition(" ")
    except OSError:
        commit, date = "unknown", ""
    if paths["request"].exists():
        status = {"state": "running", "message": "Waiting to start"}
    return web.json_response({
        # Never show a user name or token that is part of the address.
        "repo": repo.split("@")[-1] if "://" in repo else repo,
        # "local-copy" means it was installed from files rather than from Git.
        "version": f"{commit[:7]} {date}".strip() if date else commit,
        "state": status.get("state", ""),
        "message": status.get("message", ""),
        "time": status.get("time", ""),
    })


async def start_update(request):
    """Only leaves a note; a separate root service does the work."""
    if not same_origin(request):
        raise web.HTTPForbidden()
    log.info("update requested by %s", request.remote)
    request.app["update"]["request"].touch()
    return web.json_response({})


async def stream(request):
    target = get_target(request)
    try:
        connector, base = await target.video.acquire()
    except (OSError, RuntimeError) as error:
        log.error("%s video: %s", target.id, error)
        raise web.HTTPServiceUnavailable(text=str(error))
    try:
        timeout = aiohttp.ClientTimeout(total=None, sock_read=30)
        async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
            # advance_headers stops Chrome showing the stream one frame late.
            async with session.get(f"{base}/stream?advance_headers=1") as upstream:
                response = web.StreamResponse(status=upstream.status, headers={
                    "Content-Type": upstream.headers.get("Content-Type", ""),
                    "Cache-Control": "no-store",
                })
                await response.prepare(request)
                async for chunk in upstream.content.iter_any():
                    await response.write(chunk)
        return response
    except (aiohttp.ClientError, ConnectionResetError, asyncio.TimeoutError):
        raise web.HTTPBadGateway()
    finally:
        target.video.release()


def clamp(value, low, high):
    return min(max(int(value), low), high)


def input_frame(message):
    """Turn a browser message into (serial frame, whether something is held)."""
    kind = message["t"]
    if kind == "keys":
        mods = clamp(message["mods"], 0, 255)
        keys = [clamp(k, 0, 255) for k in message["keys"][:6]]
        return p.keyboard(mods, keys), bool(mods or keys)
    if kind == "abs":
        buttons = clamp(message["buttons"], 0, 31)
        return p.mouse_abs(float(message["x"]), float(message["y"]), buttons,
                           clamp(message.get("wheel", 0), -127, 127)), bool(buttons)
    if kind == "rel":
        buttons = clamp(message["buttons"], 0, 31)
        return p.mouse_rel(clamp(message["dx"], -127, 127), clamp(message["dy"], -127, 127),
                           buttons, clamp(message.get("wheel", 0), -127, 127)), bool(buttons)
    if kind == "switch":
        return p.switch(*SWITCHES[message["name"]]), None
    if kind == "release":
        return p.encode(p.MSG_RELEASE_ALL), False
    raise ValueError(f"unknown message {kind!r}")


async def websocket(request):
    target = get_target(request)
    if not same_origin(request):
        raise web.HTTPForbidden()
    ws = web.WebSocketResponse(heartbeat=5, max_msg_size=1024)
    await ws.prepare(request)
    request.app["sockets"].add(ws)
    held, last_heard = False, time.monotonic()

    async def watch():
        nonlocal held
        while not ws.closed:
            if held and time.monotonic() - last_heard > HELD_TIMEOUT:
                target.link.send(p.encode(p.MSG_RELEASE_ALL))
                held = False
            if not logged_in(request):
                await ws.close()
                break
            await ws.send_json({"t": "status", **target.link.status()})
            await asyncio.sleep(0.2)

    watcher = asyncio.create_task(watch())
    try:
        async for msg in ws:
            if msg.type != web.WSMsgType.TEXT:
                continue
            last_heard = time.monotonic()
            try:
                message = json.loads(msg.data)
                if message["t"] == "alive":
                    continue
                frame, holding = input_frame(message)
            except (KeyError, ValueError, TypeError) as error:
                log.warning("bad input message: %r", error)
                continue
            if holding is not None:
                held = holding
            else:
                log.info("%s: %s pressed by %s", target.id, message["name"], request.remote)
            target.link.send(frame)
    finally:
        watcher.cancel()
        target.link.send(p.encode(p.MSG_RELEASE_ALL))
        request.app["sockets"].discard(ws)
    return ws


async def index(request):
    return web.FileResponse(HERE / "web" / "index.html")


async def on_shutdown(app):
    for ws in set(app["sockets"]):
        await ws.close()


async def on_cleanup(app):
    for target in app["targets"].values():
        target.link.close()
        await target.video.close()


def make_app(config, password):
    app = web.Application(middlewares=[require_login])
    run_dir = config.get("run_dir", "/run/multikvm")
    binary = config.get("ustreamer", "ustreamer")
    app["password"] = password
    app["macro_file"] = Path(config.get("state_dir", "/var/lib/multikvm")) / "macros.json"
    app["sessions"] = {}
    app["update"] = {
        "conf": Path(config.get("update_conf", "/etc/multikvm/update.conf")),
        "status": Path(config.get("update_status", "/var/lib/multikvm-update/status")),
        "request": Path(config.get("state_dir", "/var/lib/multikvm")) / "update-request",
        "version": Path(config.get("version_file", HERE / "version")),
    }
    app["sockets"] = set()
    app["login_lock"] = asyncio.Lock()
    app["targets"] = {t["id"]: Target(t, run_dir, binary) for t in config["target"]}
    app.router.add_get("/", index)
    app.router.add_post("/login", login)
    app.router.add_get("/api/targets", targets)
    app.router.add_get("/api/{id}/stream", stream)
    app.router.add_get("/api/{id}/ws", websocket)
    app.router.add_get("/api/{id}/snapshot", snapshot)
    app.router.add_get("/api/macros", get_macros)
    app.router.add_put("/api/macros", put_macros)
    app.router.add_get("/api/update", get_update)
    app.router.add_post("/api/update", start_update)
    app.router.add_static("/", HERE / "web")
    app.on_shutdown.append(on_shutdown)
    app.on_cleanup.append(on_cleanup)
    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="/etc/multikvm/config.toml")
    parser.add_argument("--password-file", default="/etc/multikvm/password")
    parser.add_argument("--set-password", action="store_true")
    args = parser.parse_args()
    password_file = Path(args.password_file)

    if args.set_password:
        password = os.environ.get("MULTIKVM_PASSWORD") or getpass.getpass("New password: ")
        if len(password) < 8:
            sys.exit("Use at least 8 characters.")
        password_file.write_text(hash_password(password) + "\n")
        return

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    with open(args.config, "rb") as f:
        config = tomllib.load(f)
    context = None
    if config.get("cert"):
        context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        context.load_cert_chain(config["cert"], config["key"])
    elif config.get("host", "127.0.0.1") != "127.0.0.1":
        sys.exit("Refusing to listen on the network without HTTPS: set cert and key.")

    async def build():
        return make_app(config, password_file.read_text().strip())

    web.run_app(build(), host=config.get("host", "127.0.0.1"),
                port=config.get("port", 8443), ssl_context=context, access_log=None)


if __name__ == "__main__":
    main()
