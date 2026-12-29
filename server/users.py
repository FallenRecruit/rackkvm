"""Accounts, stored in one JSON file that only the service can read."""
import hashlib
import json
import os
import re
import secrets
import time

EMAIL = re.compile(r'[^@\s,;:<>()"\\]+@[^@\s,;:<>()"\\]+')


def hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}:{digest.hex()}"


def check_password(password, stored):
    salt = bytes.fromhex(stored.split(":")[0])
    return secrets.compare_digest(hash_password(password, salt), stored)


# Checked for unknown addresses, so they take as long to reject as known ones.
NOBODY = hash_password(secrets.token_hex())


def clean_email(value):
    email = str(value).strip().lower()
    if len(email) > 254 or not EMAIL.fullmatch(email):
        raise ValueError("Enter a valid email address")
    return email


def clean_name(value):
    name = str(value).strip()
    if not 0 < len(name) <= 40 or not name.isprintable():
        raise ValueError("First and last name need 1-40 characters")
    return name


def clean_password(value):
    if not 8 <= len(str(value)) <= 200:
        raise ValueError("The password needs 8-200 characters")
    return str(value)


def save_private(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.chmod(temporary, 0o600)
    temporary.replace(path)


def load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


class Users:
    """Keyed by email. A user without a password has not accepted the invitation."""

    def __init__(self, path):
        self.path = path
        self.all = load(path)

    def get(self, email):
        return self.all.get(email)

    def add(self, email, first, last, admin=False, password=None):
        email = clean_email(email)
        if email in self.all:
            raise ValueError("That email address already has an account")
        self.all[email] = {
            "first": clean_name(first), "last": clean_name(last), "admin": bool(admin),
            "password": hash_password(clean_password(password)) if password else None,
        }
        save_private(self.path, self.all)
        return email

    def can_use(self, email, computer):
        user = self.all.get(email)
        return bool(user) and (user["admin"] or computer in user.get("computers", []))

    def set_computers(self, email, computers):
        if email not in self.all:
            raise ValueError("No such user")
        self.all[email]["computers"] = sorted(set(computers))
        save_private(self.path, self.all)

    def keep_computers(self, existing):
        """Forget deleted computers, so reusing an ID does not hand out access."""
        for user in self.all.values():
            if "computers" in user:
                user["computers"] = [c for c in user["computers"] if c in existing]
        save_private(self.path, self.all)

    def remove(self, email):
        user = self.all.get(email)
        if user is None:
            raise ValueError("No such user")
        others = [u for e, u in self.all.items() if e != email]
        if user["admin"] and not any(u["admin"] and u["password"] for u in others):
            raise ValueError("That is the only administrator")
        del self.all[email]
        save_private(self.path, self.all)

    def verify(self, email, password):
        user = self.all.get(str(email).strip().lower())
        stored = user and user["password"]
        return check_password(password, stored or NOBODY) and bool(stored)

    def new_token(self, email, seconds):
        """A one-time code for setting a password. Only its hash is kept."""
        token = secrets.token_urlsafe(32)
        self.all[email]["token"] = [_digest(token), time.time() + seconds]
        save_private(self.path, self.all)
        return token

    def set_password(self, token, password):
        password = clean_password(password)
        digest = _digest(str(token))
        for email, user in self.all.items():
            stored, expires = user.get("token") or ("", 0)
            if secrets.compare_digest(stored, digest) and expires > time.time():
                user["password"] = hash_password(password)
                del user["token"]
                save_private(self.path, self.all)
                return email
        raise ValueError("That link has expired or was already used")


def _digest(token):
    return hashlib.sha256(token.encode()).hexdigest()
