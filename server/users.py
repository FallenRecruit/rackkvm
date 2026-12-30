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


POINTER = "#ff3b5c"  # the ring shown where a user points


def clean_colour(value):
    colour = str(value).lower()
    if not re.fullmatch(r"#[0-9a-f]{6}", colour):
        raise ValueError("Choose a colour")
    return colour


# H.264 quality, as the encoder's quantiser: a lower number keeps more detail.
QUALITIES = {"low": 32, "medium": 28, "high": 24, "best": 19}
QUALITY = "high"
MBIT, MBIT_LIMITS = 10, (1, 100)  # the "custom" quality's network target


def clean_mbit(value):
    low, high = MBIT_LIMITS
    if type(value) not in (int, float) or not low <= value <= high:
        raise ValueError(f"Choose a target from {low} to {high} Mbit/s")
    return value


def clean_quality(value):
    if value != "custom" and value not in QUALITIES:
        raise ValueError("Choose a quality")
    return value


# Either-or preferences; the first of each is the default.
CHOICES = {
    "menu": ("scroll", "dropdown"),  # how phones show the settings categories
    "button": ("settings", "icon"),  # top right of the main page
    "bars": ("fixed", "floating", "tools"),  # which of the main page's top bars float
    "fade": ("never", "away"),  # whether floating bars hide while the pointer is elsewhere
    "lamps": ("stacked", "row"),  # the status and lock lights in each box
    "fps": ("source", "30", "20", "15", "10"),  # H.264 frames a second, at most
    "still": ("1", "5", "10", "30"),  # seconds between frames of an unchanged screen
}


def clean_choice(key, value):
    if key not in CHOICES or value not in CHOICES[key]:
        raise ValueError("That is not one of the choices")
    return value


def check_users(users):
    """Validate the accounts in a backup file. Raises ValueError."""
    bad = ValueError("The backup's user accounts are damaged")
    if not isinstance(users, dict):
        raise bad
    result = {}
    for email, user in users.items():
        try:
            stored, computers = user["password"], user.get("computers", [])
            if stored is not None and not re.fullmatch(r"[0-9a-f]{32}:[0-9a-f]{128}", stored):
                raise bad
            if not all(isinstance(c, str) for c in computers):
                raise bad
            result[clean_email(email)] = {
                "first": clean_name(user["first"]), "last": clean_name(user["last"]),
                "admin": user["admin"] is True, "password": stored, "computers": list(computers),
                "colour": clean_colour(user.get("colour", POINTER)),
                "quality": clean_quality(user.get("quality", QUALITY)),
                "mbit": clean_mbit(user.get("mbit", MBIT)),
                **{key: clean_choice(key, user.get(key, values[0]))
                   for key, values in CHOICES.items()},
            }
        except (AttributeError, KeyError, TypeError, ValueError):
            raise bad
    if not any(u["admin"] and u["password"] for u in result.values()):
        raise ValueError("The backup has no administrator who can log in")
    return result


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

    def replace(self, users):
        self.all = users
        save_private(self.path, self.all)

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

    def change_password(self, email, password):
        user = self.all[email]
        user["password"] = hash_password(clean_password(password))
        user.pop("token", None)  # an unused reset link stops working
        save_private(self.path, self.all)

    def colour(self, email):
        return self.all.get(email, {}).get("colour", POINTER)

    def set_colour(self, email, colour):
        self.all[email]["colour"] = clean_colour(colour)
        save_private(self.path, self.all)

    def quality(self, email):
        return self.all.get(email, {}).get("quality", QUALITY)

    def mbit(self, email):
        return self.all.get(email, {}).get("mbit", MBIT)

    def set_quality(self, email, quality, mbit=None):
        quality = clean_quality(quality)
        if mbit is not None:
            self.all[email]["mbit"] = clean_mbit(mbit)
        self.all[email]["quality"] = quality
        save_private(self.path, self.all)

    def choice(self, email, key):
        return self.all.get(email, {}).get(key, CHOICES[key][0])

    def set_choice(self, email, key, value):
        self.all[email][key] = clean_choice(key, value)
        save_private(self.path, self.all)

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
