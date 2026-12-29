"""Outgoing mail through the administrator's own SMTP server."""
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urlsplit

from users import clean_email

PORTS = {"starttls": 587, "tls": 465, "none": 25}


def check_settings(submitted, current):
    """Validate the form. A blank password keeps the saved one."""
    try:
        settings = {key: str(submitted.get(key, "")).strip()
                    for key in ("host", "security", "username", "sender", "url")}
        password = str(submitted.get("password", ""))
        security = settings["security"]
        port = int(submitted.get("port") or PORTS[security])
    except (AttributeError, KeyError, TypeError, ValueError):
        raise ValueError("Check the port and security settings")
    if not settings["host"] or any(c.isspace() for c in settings["host"]):
        raise ValueError("Enter the mail server's name or address")
    if security not in PORTS or not 0 < port < 65536:
        raise ValueError("Check the port and security settings")
    settings["sender"] = clean_email(settings["sender"])
    url = urlsplit(settings["url"])
    if url.scheme not in ("http", "https") or not url.netloc:
        raise ValueError("The web address should look like https://kvm.example.com")
    settings["url"] = f"{url.scheme}://{url.netloc}"
    if not password and settings["username"] and current.get("password"):
        # Never send a saved password to a server it was not entered for.
        if (settings["host"], security) != (current.get("host"), current.get("security")):
            raise ValueError("Enter the password again for the new server")
        password = current["password"]
    any_hostname = submitted.get("any_hostname") in (True, "on")
    return {**settings, "any_hostname": any_hostname, "port": port, "password": password if settings["username"] else ""}


def send(settings, to, subject, body):
    """Blocks, so call it from a thread. Raises OSError or smtplib.SMTPException."""
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = settings["sender"], to, subject
    message.set_content(body)
    context = ssl.create_default_context()
    if settings.get("any_hostname"):
        # Only the name goes unchecked; the certificate must still be a trusted one.
        context.check_hostname = False
    if settings["security"] == "tls":
        server = smtplib.SMTP_SSL(settings["host"], settings["port"], timeout=20, context=context)
    else:
        server = smtplib.SMTP(settings["host"], settings["port"], timeout=20)
    with server:
        if settings["security"] == "starttls":
            server.starttls(context=context)
        if settings["username"]:
            server.login(settings["username"], settings["password"])
        server.send_message(message)
