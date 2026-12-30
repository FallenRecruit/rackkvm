"""Web routes for signing in, first-run setup, password reset and administration."""
import asyncio
import functools
import logging
import secrets
import smtplib
import time
from urllib.parse import urlsplit

from aiohttp import web

import mailer
from users import CHOICES, check_password, clean_email, load, save_private

log = logging.getLogger("kvmd")
COOKIE = "multikvm"
SESSION_SECONDS = 12 * 3600
INVITE_SECONDS = 72 * 3600
RESET_SECONDS = 3600
PUBLIC = {"/login", "/login.html", "/setup.html", "/forgot.html", "/reset.html",
          "/style.css", "/mobile.css", "/account.js", "/theme.js",
          "/manifest.json", "/icon-192.png", "/icon-512.png",
          "/publicsans-latin.woff2", "/publicsans-latin-ext.woff2",
          "/exo2-latin.woff2", "/exo2-latin-ext.woff2", "/api/setup", "/api/forgot", "/api/reset",
          "/branding.css", "/branding/logo.png"}
ADMIN_PAGES = {"/settings.html", "/admin.html"}


def same_origin(request):
    origin = request.headers.get("Origin")
    return origin is not None and urlsplit(origin).netloc == request.host


def current_email(request):
    """The signed-in user's address, or None. Removed users stop matching at once."""
    expiry, email = request.app["sessions"].get(request.cookies.get(COOKIE), (0, None))
    return email if expiry > time.time() and request.app["users"].get(email) else None


def logged_in(request):
    return current_email(request) is not None


def is_admin(request):
    email = current_email(request)
    return email is not None and request.app["users"].get(email)["admin"]


def can_use(request, computer):
    return request.app["users"].can_use(current_email(request), computer)


def admin_only(handler):
    @functools.wraps(handler)
    async def checked(request):
        if not is_admin(request):
            raise web.HTTPForbidden(text="Only an administrator can do that")
        return await handler(request)
    return checked


@web.middleware
async def require_login(request, handler):
    page = request.path == "/" or request.path.endswith(".html")
    # Setup is for an empty box only; once there is an account the page is gone.
    if request.path == "/setup.html" and request.app["users"].all:
        raise web.HTTPFound("/login.html")
    if request.path not in PUBLIC:
        if not logged_in(request):
            if page:
                raise web.HTTPFound("/login.html")
            raise web.HTTPUnauthorized()
        if request.path in ADMIN_PAGES and not is_admin(request):
            raise web.HTTPFound("/")
    response = await handler(request)
    if isinstance(response, web.FileResponse) or request.path == "/":
        branded = request.app["branding"].page(request.path)
        if branded:
            response = web.Response(text=branded[0], content_type=branded[1])
    if not response.prepared:
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
    return response


def audit(request, action, email=None):
    """Record a change. Give the email where the session does not say who it is."""
    request.app["audit"].record(email or current_email(request), request.remote, action)


def end_sessions(app, email, keep=None):
    for token, (_, owner) in list(app["sessions"].items()):
        if owner == email and token != keep:
            del app["sessions"][token]


def start_session(request, response, email):
    token = secrets.token_urlsafe(32)
    request.app["sessions"][token] = (time.time() + SESSION_SECONDS, email)
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
                        samesite="Strict", secure=request.secure)


async def body(request):
    """The JSON object sent by our own pages."""
    if not same_origin(request):
        raise web.HTTPForbidden()
    try:
        data = await request.json()
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise web.HTTPBadRequest()
    return data


# ------------------------------------------------------------------ Signing in

async def confirm_password(request, password):
    """Ask again before anything that exposes or destroys the whole box's data."""
    async with request.app["login_lock"]:
        if not request.app["users"].verify(current_email(request), str(password)):
            await asyncio.sleep(1)
            raise web.HTTPForbidden(text="That is not your password")


async def login(request):
    if not same_origin(request):
        raise web.HTTPForbidden()
    form = await request.post()
    email = str(form.get("email", "")).strip().lower()
    async with request.app["login_lock"]:  # one guess at a time
        ok = request.app["users"].verify(email, str(form.get("password", "")))
        if not ok:
            await asyncio.sleep(1)
    if not ok:
        raise web.HTTPFound("/login.html?failed")
    response = web.HTTPFound("/")
    start_session(request, response, email)
    raise response


async def logout(request):
    if not same_origin(request):
        raise web.HTTPForbidden()
    request.app["sessions"].pop(request.cookies.get(COOKIE), None)
    return web.json_response({})


async def me(request):
    email = current_email(request)
    user = request.app["users"].get(email)
    return web.json_response({"email": email, "first": user["first"],
                              "last": user["last"], "admin": user["admin"],
                              "colour": request.app["users"].colour(email),
                              "quality": request.app["users"].quality(email),
                              "mbit": request.app["users"].mbit(email),
                              **{key: request.app["users"].choice(email, key) for key in CHOICES}})


async def setup_needed(request):
    return web.json_response({"needed": not request.app["users"].all})


async def setup(request):
    """Create the first administrator, proven by the password chosen at install."""
    data = await body(request)
    app = request.app
    async with app["login_lock"]:
        if app["users"].all:
            raise web.HTTPForbidden(text="Setup has already been done")
        if not check_password(str(data.get("shared", "")), app["password"]):
            await asyncio.sleep(1)
            raise web.HTTPForbidden(text="That is not the install password")
        try:
            if not data.get("password"):
                raise ValueError("Choose a password")
            email = app["users"].add(data.get("email", ""), data.get("first", ""),
                                     data.get("last", ""), True, data["password"])
        except ValueError as error:
            raise web.HTTPBadRequest(text=str(error))
    audit(request, "Set up the box and created the first administrator", email)
    response = web.json_response({})
    start_session(request, response, email)
    return response


async def change_password(request):
    """For the signed-in user. Everywhere else they are signed in is signed out."""
    data = await body(request)
    email = current_email(request)
    await confirm_password(request, data.get("current", ""))
    try:
        request.app["users"].change_password(email, data.get("password", ""))
    except ValueError as error:
        raise web.HTTPBadRequest(text=str(error))
    end_sessions(request.app, email, keep=request.cookies.get(COOKIE))
    audit(request, "Changed their password")
    return web.json_response({})


async def set_colour(request):
    data = await body(request)
    try:
        request.app["users"].set_colour(current_email(request), data.get("colour", ""))
    except ValueError as error:
        raise web.HTTPBadRequest(text=str(error))
    audit(request, "Changed their pointer colour")
    return web.json_response({})


async def set_quality(request):
    data = await body(request)
    try:
        request.app["users"].set_quality(current_email(request), str(data.get("quality", "")),
                                         data.get("mbit"))
    except ValueError as error:
        raise web.HTTPBadRequest(text=str(error))
    quality = request.app["users"].quality(current_email(request))
    if quality == "custom":
        quality = f"custom, {request.app['users'].mbit(current_email(request))} Mbit/s"
    audit(request, f"Changed their video quality to {quality}")
    return web.json_response({})


async def set_preference(request):
    data = await body(request)
    key, value = str(data.get("key", "")), data.get("value")
    try:
        request.app["users"].set_choice(current_email(request), key, value)
    except ValueError as error:
        raise web.HTTPBadRequest(text=str(error))
    what = {"menu": "phone menu style", "button": "main page button", "lamps": "status light layout", "bars": "top bar position", "fade": "floating bar fading",
            "fps": "video frame rate", "still": "still screen video setting"}[key]
    audit(request, f"Changed their {what}")
    return web.json_response({})


# -------------------------------------------------------------- Password links

async def send_mail(app, to, subject, text):
    """Returns why it failed, or None."""
    settings = load(app["mail_file"])
    if not settings:
        return "Email is not set up yet"
    try:
        await asyncio.to_thread(mailer.send, settings, to, subject, text)
    except (OSError, smtplib.SMTPException, ValueError) as error:
        log.error("could not send mail: %s", error)
        return f"Could not send the email: {error}"


def password_link(app, email, seconds, base):
    # In the fragment, so the code never appears in a request or a server log.
    return f"{base}/reset.html#{app['users'].new_token(email, seconds)}"


async def forgot(request):
    """Answers the same whether or not the address has an account."""
    data = await body(request)
    app = request.app
    email = str(data.get("email", "")).strip().lower()
    # The configured address, never the request's Host header, which can be forged.
    base = load(app["mail_file"]).get("url")
    now = time.monotonic()
    if base and app["users"].get(email) and now - app["reset_sent"].get(email, -60) >= 60:
        app["reset_sent"][email] = now
        link = password_link(app, email, RESET_SECONDS, base)
        task = asyncio.create_task(send_mail(
            app, email, f"Reset your {app['branding'].name} password",
            f"Open this link within an hour to choose a new password:\n\n{link}\n\n"
            "If you did not ask for this, ignore this email."))
        app["tasks"].add(task)
        task.add_done_callback(app["tasks"].discard)
    return web.json_response({})


async def reset(request):
    data = await body(request)
    try:
        email = request.app["users"].set_password(data.get("token", ""),
                                                  data.get("password", ""))
    except ValueError as error:
        raise web.HTTPBadRequest(text=str(error))
    end_sessions(request.app, email)
    audit(request, "Set a password from an emailed link", email)
    return web.json_response({})


# -------------------------------------------------------------- Administration

async def invite(request, email):
    """Email a link to choose a password; hand it to the admin if that fails."""
    app = request.app
    base = load(app["mail_file"]).get("url") or request.headers["Origin"]
    link = password_link(app, email, INVITE_SECONDS, base)
    error = await send_mail(app, email, f"Your {app['branding'].name} account",
                            f"An account has been made for you. Open this link within three "
                            f"days to choose your password:\n\n{link}\n")
    return web.json_response({"error": error, "link": link} if error else {})


@admin_only
async def list_users(request):
    return web.json_response([
        {"email": email, "first": u["first"], "last": u["last"], "admin": u["admin"],
         "invited": not u["password"], "computers": u.get("computers", [])}
        for email, u in sorted(request.app["users"].all.items())])


@admin_only
async def add_user(request):
    data = await body(request)
    try:
        email = request.app["users"].add(data.get("email", ""), data.get("first", ""),
                                         data.get("last", ""), data.get("admin") is True)
    except ValueError as error:
        raise web.HTTPBadRequest(text=str(error))
    admin = " as an administrator" if data.get("admin") is True else ""
    audit(request, f"Added user {email}{admin}")
    return await invite(request, email)


@admin_only
async def send_link(request):
    await body(request)
    email = request.match_info["email"]
    if not request.app["users"].get(email):
        raise web.HTTPNotFound()
    audit(request, f"Sent {email} a password link")
    return await invite(request, email)


@admin_only
async def set_computers(request):
    data = await body(request)
    wanted = data.get("computers")
    targets = request.app["targets"]
    if not isinstance(wanted, list) or not all(isinstance(c, str) and c in targets for c in wanted):
        raise web.HTTPBadRequest(text="Unknown computer. Reload the page.")
    email = request.match_info["email"]
    try:
        request.app["users"].set_computers(email, wanted)
    except ValueError as error:
        raise web.HTTPBadRequest(text=str(error))
    names = ", ".join(targets[c].name for c in wanted) or "none"
    audit(request, f"Set the computers for {email} to: {names}")
    return web.json_response({})


@admin_only
async def remove_user(request):
    if not same_origin(request):
        raise web.HTTPForbidden()
    email = request.match_info["email"]
    if email == current_email(request):
        raise web.HTTPBadRequest(text="You cannot remove your own account")
    try:
        request.app["users"].remove(email)
    except ValueError as error:
        raise web.HTTPBadRequest(text=str(error))
    end_sessions(request.app, email)
    audit(request, f"Removed user {email}")
    return web.json_response({})


@admin_only
async def get_mail(request):
    settings = load(request.app["mail_file"])
    saved = bool(settings.pop("password", ""))
    return web.json_response({**settings, "has_password": saved})


@admin_only
async def put_mail(request):
    data = await body(request)
    path = request.app["mail_file"]
    old = load(path)
    try:
        new = mailer.check_settings(data, old)
    except ValueError as error:
        raise web.HTTPBadRequest(text=str(error))
    save_private(path, new)
    # Which settings, never their values: one of them is a password.
    changed = sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))
    if changed:
        audit(request, f"Changed the email settings: {', '.join(changed)}")
    return web.json_response({})


@admin_only
async def test_mail(request):
    """Send to the signed-in administrator only."""
    await body(request)
    to = clean_email(current_email(request))
    error = await send_mail(request.app, to, f"{request.app['branding'].name} test email",
                            "Email is working.\n")
    return web.json_response({"error": error, "to": to})


@admin_only
async def get_audit(request):
    return web.json_response(request.app["audit"].recent())


# ------------------------------------------------------------------ Branding

async def brand_css(request):
    return web.Response(text=request.app["branding"].css(), content_type="text/css")


async def brand_logo(request):
    logo = request.app["branding"].logo
    if not logo:
        raise web.HTTPNotFound()
    return web.Response(body=logo, content_type="image/png")


@admin_only
async def get_branding(request):
    return web.json_response(request.app["branding"].data)


@admin_only
async def put_branding(request):
    data = await body(request)
    try:
        changed = request.app["branding"].submit(data)
    except ValueError as error:
        raise web.HTTPBadRequest(text=str(error))
    if changed:
        audit(request, f"Changed the branding: {', '.join(changed)}")
    return web.json_response({})


def add_routes(router):
    router.add_get("/branding.css", brand_css)
    router.add_get("/branding/logo.png", brand_logo)
    router.add_get("/api/branding", get_branding)
    router.add_put("/api/branding", put_branding)
    router.add_get("/api/audit", get_audit)
    router.add_post("/login", login)
    router.add_post("/api/logout", logout)
    router.add_get("/api/me", me)
    router.add_post("/api/password", change_password)
    router.add_put("/api/colour", set_colour)
    router.add_put("/api/preference", set_preference)
    router.add_put("/api/quality", set_quality)
    router.add_get("/api/setup", setup_needed)
    router.add_post("/api/setup", setup)
    router.add_post("/api/forgot", forgot)
    router.add_post("/api/reset", reset)
    router.add_get("/api/users", list_users)
    router.add_post("/api/users", add_user)
    router.add_post("/api/users/{email}/link", send_link)
    router.add_put("/api/users/{email}/computers", set_computers)
    router.add_delete("/api/users/{email}", remove_user)
    router.add_get("/api/mail", get_mail)
    router.add_put("/api/mail", put_mail)
    router.add_post("/api/mail/test", test_mail)
