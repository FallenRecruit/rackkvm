#!/usr/bin/env python3
"""MultiKVM web server: login, video proxy and input forwarding."""
import argparse
import asyncio
import getpass
import json
import logging
import os
import re
import secrets
import sys
import time
import tomllib
from pathlib import Path

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
# Installed, kvmproto.py sits next to this file; in the repository it is in tools/.
sys.path.append(str(HERE.parent / "tools"))

import h264  # noqa: E402
from audit import Audit  # noqa: E402
from branding import Branding, check as check_branding  # noqa: E402
from certificate import Certificate  # noqa: E402
import accounts  # noqa: E402
import mailer  # noqa: E402
import devices  # noqa: E402
import kvmproto as p  # noqa: E402
from accounts import admin_only, can_use, logged_in, require_login, same_origin  # noqa: E402
from link import Link  # noqa: E402
from users import QUALITIES, Users, check_users, hash_password, load, save_private  # noqa: E402
from video import Video  # noqa: E402

log = logging.getLogger("kvmd")
# Drop all held keys if a browser holding some goes silent this long.
HELD_TIMEOUT = 1.0
SWITCHES = {"power": (0, 200), "reset": (1, 200), "forceoff": (0, 5000)}


class Target:
    def __init__(self, config, run_dir, binary):
        self.id = config["id"]
        self.name = config.get("name", self.id)
        self.config = {"id": self.id, "name": self.name, "video": config["video"],
                       "serial": config["serial"],
                       "resolution": config.get("resolution", "1920x1080"),
                       "fps": config.get("fps", 60)}
        self.link = Link(config["serial"])
        self.video = Video(config, run_dir, binary)
        self.video_bytes, self.meter = 0, None

    def same_hardware(self, config):
        return all(self.config[key] == config[key]
                   for key in ("video", "serial", "resolution", "fps"))

    async def close(self):
        self.link.close()
        await self.video.close()


def check_targets(submitted, allowed):
    """Validate the list from the settings page. Raises ValueError with a reason.

    Device paths must be ones found on this box or already configured, so the page
    cannot point the server at arbitrary files or network addresses.
    """
    if not isinstance(submitted, list) or len(submitted) > 32:
        raise ValueError("Expected a list of at most 32 computers")
    result, used = [], set()
    for entry in submitted:
        try:
            target = {"id": str(entry["id"]), "name": str(entry["name"]).strip(),
                      "video": str(entry["video"]), "serial": str(entry["serial"]),
                      "resolution": str(entry["resolution"]), "fps": int(entry["fps"])}
        except (KeyError, TypeError, ValueError):
            raise ValueError("A computer is missing a setting")
        name = target["name"] or target["id"]
        if not re.fullmatch(r"[a-z0-9-]{1,20}", target["id"]):
            raise ValueError(f"{name}: the ID needs 1-20 lower case letters, digits or dashes")
        if not 0 < len(target["name"]) <= 40:
            raise ValueError(f"{name}: the name needs 1-40 characters")
        if not re.fullmatch(r"\d{3,4}x\d{3,4}", target["resolution"]):
            raise ValueError(f"{name}: bad resolution")
        if not 1 <= target["fps"] <= 120:
            raise ValueError(f"{name}: frames per second must be 1-120")
        for kind in ("video", "serial"):
            if target[kind] not in allowed[kind]:
                raise ValueError(f"{name}: choose a {kind} device")
        for value in (("id", target["id"]), ("video", target["video"]),
                      ("serial", target["serial"])):
            if value in used:
                raise ValueError(f"{name}: its {value[0]} is already used by another computer")
            used.add(value)
        result.append(target)
    return result


async def apply_targets(app, configs):
    """Switch to a new list, leaving computers with unchanged hardware running."""
    old, new, replaced = app["targets"], {}, []
    for config in configs:
        current = old.get(config["id"])
        if current and current.same_hardware(config):
            current.name = current.config["name"] = config["name"]
            new[current.id] = current
    for target_id, target in old.items():
        if new.get(target_id) is not target:
            replaced.append(target)
    for target in replaced:
        for ws, target_id in list(app["sockets"].items()):
            if target_id == target.id:
                await ws.close()
        await target.close()
    for config in configs:
        if config["id"] not in new:
            new[config["id"]] = Target(config, app["run_dir"], app["binary"])
    old.clear()
    old.update((config["id"], new[config["id"]]) for config in configs)


def found_devices(app):
    configured = [t.config for t in app["targets"].values()]
    return {
        "video": devices.video(app["dev_dir"], app["sys_dir"], [c["video"] for c in configured]),
        "serial": devices.serial(app["dev_dir"], app["sys_dir"], [c["serial"] for c in configured]),
    }


@admin_only
async def get_settings(request):
    return web.json_response({
        "targets": [{**t.config, "online": t.link.status()["online"]}
                    for t in request.app["targets"].values()],
        "devices": found_devices(request.app),
    })


@admin_only
async def put_settings(request):
    if not same_origin(request):
        raise web.HTTPForbidden()
    app = request.app
    async with app["settings_lock"]:
        allowed = {kind: {d["path"] for d in found} for kind, found in found_devices(app).items()}
        try:
            configs = check_targets(await request.json(), allowed)
        except ValueError as error:
            raise web.HTTPBadRequest(text=str(error))
        temporary = app["targets_file"].with_suffix(".tmp")
        temporary.write_text(json.dumps(configs, indent=2), encoding="utf-8")
        temporary.replace(app["targets_file"])
        old = {t.id: t.config for t in app["targets"].values()}
        await apply_targets(app, configs)
        app["users"].keep_computers(app["targets"])
    new = {c["id"]: c for c in configs}
    changes = [f"added {new[i]['name']}" for i in new if i not in old]
    changes += [f"removed {old[i]['name']}" for i in old if i not in new]
    for i in new:
        if i in old:
            fields = sorted(k for k in set(old[i]) | set(new[i]) if old[i].get(k) != new[i].get(k))
            if fields:
                changes.append(f"changed {new[i]['name']} ({', '.join(fields)})")
    if changes:
        accounts.audit(request, f"Computers: {'; '.join(changes)}")
    return web.json_response({})


def get_target(request):
    target = request.app["targets"].get(request.match_info["id"])
    # The same answer for "not yours" as for "does not exist".
    if target is None or not can_use(request, target.id):
        raise web.HTTPNotFound()
    return target


async def targets(request):
    return web.json_response(
        [{"id": t.id, "name": t.name, **t.link.status()}
         for t in request.app["targets"].values() if can_use(request, t.id)])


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


async def h264_stream(request):
    """The same picture as stream(), as H.264 over a WebSocket."""
    target = get_target(request)
    if not same_origin(request):
        raise web.HTTPForbidden()
    ws = web.WebSocketResponse(heartbeat=5, max_msg_size=1024)
    await ws.prepare(request)
    app = request.app
    try:
        connector, base = await target.video.acquire()
    except (OSError, RuntimeError) as error:
        log.error("%s video: %s", target.id, error)
        await ws.close()
        return ws
    app["sockets"][ws] = target.id
    tasks, encoder = [], None
    email = accounts.current_email(request)
    quality = app["users"].quality(email)
    rate = (h264.target_rate(app["users"].mbit(email)) if quality == "custom"
            else h264.constant_quality(QUALITIES[quality]))
    limit = app["users"].choice(email, "fps")
    fps = target.video.fps if limit == "source" else min(int(limit), target.video.fps)
    still = int(app["users"].choice(email, "still"))

    def count(size):  # one viewer's copy of what the capture device sent
        if target.meter is None:
            target.meter = ws
        if target.meter is ws:
            target.video_bytes += size

    keep = h264.Unchanged(still) if still > 1 else None

    async def encode(frame):
        encoder.stdin.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n"
                            % len(frame) + frame + b"\r\n")
        await encoder.stdin.drain()

    async def feed(upstream):  # capture -> ffmpeg
        if fps < target.video.fps or keep:
            await h264.relay(upstream.content, encode, count,
                             fps if fps < target.video.fps else None, keep)
            return
        async for chunk in upstream.content.iter_any():
            count(len(chunk))
            encoder.stdin.write(chunk)
            await encoder.stdin.drain()

    async def send():  # ffmpeg -> browser
        async for message in h264.frames(encoder.stdout):
            if not can_use(request, target.id):  # signed out or access removed
                break
            await ws.send_bytes(message)

    async def closed():  # the browser sends nothing; this notices it leaving
        async for _ in ws:
            pass

    try:
        encoder = await asyncio.create_subprocess_exec(
            *h264.command(app["ffmpeg"], app["gpu"], fps, rate),
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
        timeout = aiohttp.ClientTimeout(total=None, sock_read=30)
        async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
            async with session.get(f"{base}/stream") as upstream:
                tasks = [asyncio.create_task(job) for job in (feed(upstream), send(), closed())]
                await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    except (OSError, aiohttp.ClientError, asyncio.TimeoutError) as error:
        log.error("%s H.264: %s", target.id, error)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if encoder:
            if encoder.returncode is None:
                encoder.kill()
            await encoder.wait()
        if target.meter is ws:
            target.meter = None
        if keep:
            log.info("%s %s", target.id, keep.summary())
        app["sockets"].pop(ws, None)
        target.video.release()
        await ws.close()
    return ws


def certificate_or_404(app):
    if app["certificate"] is None:
        raise web.HTTPNotFound(text="This server is not using HTTPS")
    return app["certificate"]


@admin_only
async def get_certificate(request):
    return web.json_response(certificate_or_404(request.app).describe())


@admin_only
async def put_certificate(request):
    """Replace the certificate with an uploaded one, or go back to the installer's."""
    data = await accounts.body(request)
    certificate = certificate_or_404(request.app)
    await accounts.confirm_password(request, data.get("password", ""))
    try:
        if data.get("default") is True:
            certificate.use_default()
        else:
            certificate.upload(str(data.get("cert", "")), str(data.get("key", "")))
    except ValueError as error:
        raise web.HTTPBadRequest(text=str(error))
    except OSError as error:
        log.error("certificate: %s", error)
        raise web.HTTPInternalServerError(text="Could not save it; see the service log")
    accounts.audit(request, "Went back to the installer's certificate" if data.get("default") is True
                   else f"Uploaded a certificate for {', '.join(certificate.describe()['names'])}")
    return web.json_response(certificate.describe())


async def get_macros(request):
    try:
        macros = json.loads(request.app["macro_file"].read_text(encoding="utf-8"))
    except FileNotFoundError:
        macros = []
    return web.json_response(macros)


def check_macros(submitted):
    try:
        macros = [{"name": str(m["name"]).strip(), "steps": str(m["steps"])} for m in submitted]
    except (KeyError, TypeError, ValueError):
        raise ValueError("The macros are damaged")
    if len(macros) > 100 or any(not 0 < len(m["name"]) <= 40 or len(m["steps"]) > 4000
                                for m in macros):
        raise ValueError("There are too many macros, or one is too long")
    return macros


async def put_macros(request):
    """Replace the whole list; it is short and shared by every browser."""
    if not same_origin(request):
        raise web.HTTPForbidden()
    try:
        macros = check_macros(await request.json())
    except ValueError:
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


def read_changelog(path, number):
    """The installed commits, newest first, each with the version it made."""
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    changes = []
    for back, line in enumerate(lines):
        _, date, subject = (line.split(" ", 2) + ["", ""])[:3]
        version = f"1.{int(number) - back}" if number.isdigit() else ""
        changes.append({"version": version, "date": date, "change": subject})
    return changes


@admin_only
async def get_update(request):
    paths = request.app["update"]
    repo = read_settings(paths["conf"]).get("REPO", "").strip(" \"'")
    status = read_settings(paths["status"])
    try:
        commit, date, number = (paths["version"].read_text().split() + ["", ""])[:3]
    except (OSError, ValueError):
        commit, date, number = "unknown", "", ""
    if paths["request"].exists():
        status = {"state": "running", "message": "Waiting to start"}
    return web.json_response({
        # Never show a user name or token that is part of the address.
        "repo": repo.split("@")[-1] if "://" in repo else repo,
        # "local-copy" means it was installed from files rather than from Git.
        "version": f"1.{number} ({commit[:7]}, {date})" if number
                   else f"{commit[:7]} {date}".strip() if date else commit,
        "changes": read_changelog(paths["version"].with_name("changelog"), number),
        "state": status.get("state", ""),
        "message": status.get("message", ""),
        "time": status.get("time", ""),
    })


@admin_only
async def start_update(request):
    """Only leaves a note; a separate root service does the work."""
    if not same_origin(request):
        raise web.HTTPForbidden()
    accounts.audit(request, "Started a software update")
    request.app["update"]["request"].touch()
    return web.json_response({})


@admin_only
async def power(request):
    """Like an update, only leaves a note for a root service."""
    if not same_origin(request):
        raise web.HTTPForbidden()
    try:
        action = (await request.json())["action"]
    except (KeyError, TypeError, ValueError):
        raise web.HTTPBadRequest()
    if action not in ("reboot", "poweroff"):
        raise web.HTTPBadRequest()
    paths = request.app["update"]
    # Cutting an update off half way could leave a broken install.
    if paths["request"].exists() or read_settings(paths["status"]).get("state") == "running":
        raise web.HTTPConflict(text="An update is running. Try again when it has finished.")
    accounts.audit(request, "Rebooted the KVM box" if action == "reboot" else "Shut down the KVM box")
    request.app["power_request"].write_text(action, encoding="ascii")
    return web.json_response({})


# ------------------------------------------------- Backup, restore and reset

BACKUP_VERSION = 1


@admin_only
async def backup(request):
    data = await accounts.body(request)
    await accounts.confirm_password(request, data.get("password", ""))
    app = request.app
    accounts.audit(request, "Downloaded a backup")
    return web.json_response({
        "multikvm_backup": BACKUP_VERSION,
        "targets": [t.config for t in app["targets"].values()],
        "macros": load(app["macro_file"]) or [],
        "users": {email: {k: v for k, v in user.items() if k != "token"}
                  for email, user in app["users"].all.items()},
        "mail": load(app["mail_file"]),
        "branding": app["branding"].data,
    })


def check_backup(app, data):
    """Check the whole file before any of it is used. Raises ValueError."""
    if not isinstance(data, dict) or data.get("multikvm_backup") != BACKUP_VERSION:
        raise ValueError("That is not a MultiKVM backup file")
    users = check_users(data.get("users"))
    macros = check_macros(data.get("macros"))
    mail = data.get("mail")
    if mail:
        mail = mailer.check_settings(mail, {})
    # A box may not have every device plugged in, so also accept any USB port path.
    found = found_devices(app)
    allowed = {}
    for kind, folder in (("video", "v4l"), ("serial", "serial")):
        prefix = os.path.join(app["dev_dir"], folder, "by-path", "")
        allowed[kind] = {d["path"] for d in found[kind]}
        for target in data.get("targets") or []:
            path = str(target.get(kind, "")) if isinstance(target, dict) else ""
            if path.startswith(prefix) and os.path.basename(path) == path[len(prefix):]:
                allowed[kind].add(path)
    return users, macros, mail, check_targets(data.get("targets"), allowed)


def sign_everyone_out(app):
    app["sessions"].clear()
    app["reset_sent"].clear()


@admin_only
async def restore(request):
    data = await accounts.body(request)
    await accounts.confirm_password(request, data.get("password", ""))
    app, email = request.app, accounts.current_email(request)
    async with app["settings_lock"]:
        try:
            users, macros, mail, targets = check_backup(app, data.get("backup"))
            # Backups from before branding leave it as it is.
            branding = data["backup"].get("branding")
            if branding is not None:
                branding = check_branding(branding)
        except ValueError as error:
            raise web.HTTPBadRequest(text=str(error))
        sign_everyone_out(app)
        app["users"].replace(users)
        save_private(app["macro_file"], macros)
        if mail:
            save_private(app["mail_file"], mail)
        else:
            app["mail_file"].unlink(missing_ok=True)
        save_private(app["targets_file"], targets)
        if branding is not None:
            app["branding"].save(branding)
        await apply_targets(app, targets)
    accounts.audit(request, "Restored a backup", email)
    return web.json_response({})


@admin_only
async def factory_reset(request):
    """Back to a fresh install. The install password and certificate are kept."""
    data = await accounts.body(request)
    await accounts.confirm_password(request, data.get("password", ""))
    app, email = request.app, accounts.current_email(request)
    async with app["settings_lock"]:
        sign_everyone_out(app)
        app["users"].all = {}
        app["branding"].save({})
        for path in (app["users"].path, app["mail_file"], app["macro_file"],
                     app["targets_file"]):
            path.unlink(missing_ok=True)
        await apply_targets(app, app["config_targets"])
    accounts.audit(request, "Factory reset", email)
    return web.json_response({})


async def stream(request):
    target = get_target(request)
    try:
        connector, base = await target.video.acquire()
    except (OSError, RuntimeError) as error:
        log.error("%s video: %s", target.id, error)
        raise web.HTTPServiceUnavailable(text=str(error))
    response = None
    still = int(request.app["users"].choice(accounts.current_email(request), "still"))
    keep = h264.Unchanged(still) if still > 1 else None
    # Sent after each picture, so Chrome does not show it one frame late.
    between = b"\r\n--frame\r\nContent-Type: image/jpeg\r\n\r\n"
    try:
        timeout = aiohttp.ClientTimeout(total=None, sock_read=30)
        async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
            # advance_headers stops Chrome showing the stream one frame late.
            # To compare pictures they are needed whole, with their lengths.
            url = f"{base}/stream" if keep else f"{base}/stream?advance_headers=1"
            async with session.get(url) as upstream:
                response = web.StreamResponse(status=upstream.status, headers={
                    "Content-Type": ("multipart/x-mixed-replace;boundary=frame" if keep
                                     else upstream.headers.get("Content-Type", "")),
                    "Cache-Control": "no-store",
                })
                await response.prepare(request)
                if keep:
                    await response.write(between[2:])

                def count(size):  # every viewer gets the same video, so count one copy only
                    if target.meter is None:
                        target.meter = response
                    if target.meter is response:
                        target.video_bytes += size

                async def show(frame):
                    if not can_use(request, target.id):  # signed out or access removed
                        return False
                    await response.write(frame + between)

                if keep:
                    await h264.relay(upstream.content, show, count, keep=keep)
                else:
                    async for chunk in upstream.content.iter_any():
                        if not can_use(request, target.id):
                            break
                        count(len(chunk))
                        await response.write(chunk)
        return response
    except (aiohttp.ClientError, ConnectionResetError, asyncio.TimeoutError):
        raise web.HTTPBadGateway()
    finally:
        if target.meter is response:
            target.meter = None
        if keep:
            log.info("%s %s", target.id, keep.summary())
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


def describe_browser(agent):
    """A rough "Firefox on Linux" from the User-Agent; order matters in both lists."""
    def first(choices, fallback):
        return next((name for mark, name in choices if mark in agent), fallback)
    browser = first((("Edg", "Edge"), ("Firefox", "Firefox"), ("Chrome", "Chrome"),
                     ("CriOS", "Chrome"), ("Safari", "Safari")), "Unknown browser")
    system = first((("Android", "Android"), ("iPhone", "iPhone"), ("iPad", "iPad"),
                    ("Windows", "Windows"), ("Mac OS", "macOS"), ("Linux", "Linux")), "")
    return f"{browser} on {system}" if system else browser


def network_counters(sys_dir):
    """Bytes through each connected network port since boot; virtual ones are skipped."""
    result = []
    for folder in sorted(Path(sys_dir, "class", "net").glob("*")):
        if not (folder / "device").exists():
            continue
        try:
            # "1" with a live link. Unreadable while the port is switched off.
            if (folder / "carrier").read_text().strip() != "1":
                continue
            result.append({"name": folder.name, **{
                key: int((folder / "statistics" / f"{key}_bytes").read_text())
                for key in ("rx", "tx")}})
        except (OSError, ValueError):
            pass
    return result


@admin_only
async def get_status(request):
    """Running totals; the page turns the differences into rates."""
    app, now = request.app, time.monotonic()
    names = {t.id: t.name for t in app["targets"].values()}
    return web.json_response({
        "time": now,
        "viewers": [{"address": v["address"], "browser": v["browser"],
                     "user": v["user"], "computer": names.get(v["computer"], v["computer"]),
                     "seconds": int(now - v["since"])}
                    for v in app["viewers"].values()],
        "network": network_counters(app["sys_dir"]),
        "usb": [{"id": t.id, "name": t.name, "video": t.video_bytes, "serial": t.link.bytes}
                for t in app["targets"].values()],
    })


# Everyone allowed may watch a computer, but only one person at a time controls it.
REQUEST_SECONDS = 30
POINT_SECONDS = 0.5


def watching(app, target_id):
    """(socket, viewer) for each open view, oldest first."""
    return [(ws, v) for ws, v in app["viewers"].items() if v["computer"] == target_id]


def give_control(app, target_id, email):
    if app["control"].get(target_id) != email:
        # Nothing the last person was holding down may stay down.
        app["targets"][target_id].link.send(p.encode(p.MSG_RELEASE_ALL))
        log.info("%s: control given to %s", target_id, email)
    app["control"][target_id] = email
    for _, viewer in watching(app, target_id):
        if viewer["email"] == email:
            viewer["asked"], viewer["note"] = None, ""


def controller(app, target_id):
    """Who has control. If they have gone, the longest waiting person gets it."""
    here = [viewer for _, viewer in watching(app, target_id)]
    email = app["control"].get(target_id)
    if here and not any(v["email"] == email for v in here):
        asking = sorted((v for v in here if v["asked"]), key=lambda v: v["asked"])
        email = (asking or here)[0]["email"]
        give_control(app, target_id, email)
    return email


async def show_point(app, target_id, name, colour, x, y):
    """Flash where somebody is pointing on every view of this computer."""
    for ws, _ in watching(app, target_id):
        try:
            await ws.send_json({"t": "point", "name": name, "colour": colour, "x": x, "y": y})
        except ConnectionError:
            pass  # that view is closing


async def websocket(request):
    target = get_target(request)
    if not same_origin(request):
        raise web.HTTPForbidden()
    ws = web.WebSocketResponse(heartbeat=5, max_msg_size=1024)
    await ws.prepare(request)
    app = request.app
    app["sockets"][ws] = target.id
    email = accounts.current_email(request)
    user = app["users"].get(email)
    me = app["viewers"][ws] = {
        "id": secrets.token_hex(8), "email": email, "asked": None, "note": "",
        "user": f"{user['first']} {user['last']}",
        "address": request.remote, "computer": target.id, "since": time.monotonic(),
        "browser": describe_browser(request.headers.get("User-Agent", "")),
    }
    held, last_heard, last_point = False, time.monotonic(), 0.0

    async def watch():
        nonlocal held
        while not ws.closed:
            if not can_use(request, target.id):
                await ws.close()
                break
            holder = controller(app, target.id)
            mine = holder == email
            if not mine:
                held = False  # released when control moved
            elif held and time.monotonic() - last_heard > HELD_TIMEOUT:
                target.link.send(p.encode(p.MSG_RELEASE_ALL))
                held = False
            if me["asked"] and time.monotonic() - me["asked"] > REQUEST_SECONDS:
                me["asked"], me["note"] = None, "No answer. You can ask again."
            here = [v for _, v in watching(app, target.id)]
            await ws.send_json({
                "t": "status", **target.link.status(),
                "control": mine, "admin": accounts.is_admin(request),
                "holder": next((v["user"] for v in here if v["email"] == holder), ""),
                "asked": bool(me["asked"]), "note": me["note"],
                "requests": [{"id": v["id"], "name": v["user"]} for v in here
                             if mine and v["asked"]]})
            await asyncio.sleep(0.2)

    controller(app, target.id)
    watcher = asyncio.create_task(watch())
    try:
        async for msg in ws:
            if msg.type != web.WSMsgType.TEXT:
                continue
            if not can_use(request, target.id):
                break
            try:
                message = json.loads(msg.data)
                kind = message["t"]
                if kind == "ping":  # for the readout; does not count as input
                    await ws.send_json({"t": "pong", "n": float(message["n"])})
                    continue
                last_heard = time.monotonic()
                if controller(app, target.id) != email:  # watching only
                    if kind == "request" and not me["asked"]:
                        me["asked"], me["note"] = time.monotonic(), ""
                    elif kind == "take" and accounts.is_admin(request):
                        give_control(app, target.id, email)
                    elif kind == "point" and last_heard - last_point >= POINT_SECONDS:
                        x, y = float(message["x"]), float(message["y"])
                        if 0 <= x <= 1 and 0 <= y <= 1:
                            last_point = last_heard
                            await show_point(app, target.id, me["user"],
                                             app["users"].colour(email), x, y)
                    continue
                if kind == "answer":
                    for _, other in watching(app, target.id):
                        if other["id"] == message["id"] and other["asked"]:
                            if message["allow"] is True:
                                give_control(app, target.id, other["email"])
                            else:
                                other["asked"], other["note"] = None, "Your request was declined."
                    continue
                if kind in ("alive", "request", "take", "point"):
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
        if app["control"].get(target.id) == email:
            target.link.send(p.encode(p.MSG_RELEASE_ALL))
        app["sockets"].pop(ws, None)
        app["viewers"].pop(ws, None)
    return ws


async def index(request):
    return web.FileResponse(HERE / "web" / "index.html")


async def on_shutdown(app):
    for ws in list(app["sockets"]):
        await ws.close()


async def on_cleanup(app):
    for target in app["targets"].values():
        await target.close()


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
    app["certificate"] = None  # main() sets it when serving HTTPS
    app["audit"] = Audit(Path(config.get("state_dir", "/var/lib/multikvm")) / "audit.jsonl")
    app["power_request"] = Path(config.get("state_dir", "/var/lib/multikvm")) / "power-request"
    app["sockets"] = {}
    app["viewers"], app["control"] = {}, {}
    app["settings_lock"] = asyncio.Lock()
    app["login_lock"] = asyncio.Lock()
    app["run_dir"], app["binary"] = run_dir, binary
    ffmpeg = config.get("ffmpeg", "ffmpeg")
    app["ffmpeg"] = ffmpeg if isinstance(ffmpeg, list) else [ffmpeg]
    app["gpu"] = config.get("gpu", "/dev/dri/renderD128")
    state = Path(config.get("state_dir", "/var/lib/multikvm"))
    app["users"] = Users(state / "users.json")
    app["mail_file"] = state / "mail.json"
    app["branding"] = Branding(state / "branding.json")
    app["reset_sent"], app["tasks"] = {}, set()
    app["dev_dir"] = config.get("dev_dir", "/dev")
    app["sys_dir"] = config.get("sys_dir", "/sys")
    # Saved by the settings page; once it exists it replaces config.toml's list.
    app["targets_file"] = Path(config.get("state_dir", "/var/lib/multikvm")) / "targets.json"
    try:
        configs = json.loads(app["targets_file"].read_text(encoding="utf-8"))
    except FileNotFoundError:
        configs = config.get("target", [])
    # config.toml may leave these out; applying a list needs them.
    app["config_targets"] = [{"name": t["id"], "resolution": "1920x1080", "fps": 60, **t}
                             for t in config.get("target", [])]
    app["targets"] = {t["id"]: Target(t, run_dir, binary) for t in configs}
    app.router.add_get("/", index)
    accounts.add_routes(app.router)
    app.router.add_get("/api/targets", targets)
    app.router.add_get("/api/settings", get_settings)
    app.router.add_put("/api/settings", put_settings)
    app.router.add_get("/api/{id}/stream", stream)
    app.router.add_get("/api/{id}/h264", h264_stream)
    app.router.add_get("/api/{id}/ws", websocket)
    app.router.add_get("/api/{id}/snapshot", snapshot)
    app.router.add_get("/api/macros", get_macros)
    app.router.add_get("/api/certificate", get_certificate)
    app.router.add_put("/api/certificate", put_certificate)
    app.router.add_put("/api/macros", put_macros)
    app.router.add_get("/api/status", get_status)
    app.router.add_get("/api/update", get_update)
    app.router.add_post("/api/update", start_update)
    app.router.add_post("/api/power", power)
    app.router.add_post("/api/backup", backup)
    app.router.add_post("/api/restore", restore)
    app.router.add_post("/api/factory-reset", factory_reset)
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
    certificate = None
    if config.get("cert"):
        state = Path(config.get("state_dir", "/var/lib/multikvm"))
        certificate = Certificate(config["cert"], config["key"], state / "tls.pem")
    elif config.get("host", "127.0.0.1") != "127.0.0.1":
        sys.exit("Refusing to listen on the network without HTTPS: set cert and key.")

    async def build():
        app = make_app(config, password_file.read_text().strip())
        app["certificate"] = certificate
        return app

    web.run_app(build(), host=config.get("host", "127.0.0.1"),
                port=config.get("port", 443), ssl_context=certificate and certificate.context,
                access_log=None)


if __name__ == "__main__":
    main()
