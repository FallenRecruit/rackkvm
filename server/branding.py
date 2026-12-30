"""The product's own name, logo and accent colour, as set by an administrator.

Pages are rewritten as they are served, so the standard name never flashes up
first, and the sign-in pages and the installed web app get it too.
"""
import base64
import binascii
import hashlib
import json
import re
from pathlib import Path

from users import load, save_private

WEB = Path(__file__).resolve().parent / "web"
DEFAULT_NAME = "MultiKVM"
# The name is put into HTML, a script and JSON as it is, so nothing that could
# end a string or start a tag in any of them.
BAD_NAME = re.compile(r"[<>&\"`$\\{}\x00-\x1f\x7f]")
# Backups carry the logo and have to stay small enough to upload again.
MAX_LOGO = 300_000
PNG = b"\x89PNG\r\n\x1a\n"
DATA_URL = "data:image/png;base64,"


def check(data):
    """A clean copy of saved or submitted branding. Raises ValueError with a reason."""
    if not isinstance(data, dict):
        raise ValueError("Bad branding settings")
    name = str(data.get("name") or "").strip()
    if len(name) > 30 or BAD_NAME.search(name):
        raise ValueError("The name needs to be 30 characters or fewer, "
                         'without < > & " ` $ { } or backslashes')
    colour = str(data.get("colour") or "").lower()
    if colour and not re.fullmatch(r"#[0-9a-f]{6}", colour):
        raise ValueError("Bad colour")
    logo = str(data.get("logo") or "")
    if logo:
        try:
            raw = base64.b64decode(logo, validate=True)
        except (binascii.Error, ValueError):
            raise ValueError("Bad logo")
        if not raw.startswith(PNG) or len(raw) > MAX_LOGO:
            raise ValueError("The logo needs to be a PNG under 300 KB")
    clean = {"name": "" if name == DEFAULT_NAME else name, "colour": colour, "logo": logo}
    return {key: value for key, value in clean.items() if value}


class Branding:
    def __init__(self, path):
        self.path = path
        try:
            self.data = check(load(path))
        except ValueError:
            self.data = {}

    @property
    def name(self):
        return self.data.get("name", DEFAULT_NAME)

    @property
    def logo(self):
        return base64.b64decode(self.data.get("logo", ""))

    def save(self, data):
        self.data = check(data)
        if self.data:
            save_private(self.path, self.data)
        else:
            self.path.unlink(missing_ok=True)

    def submit(self, sent):
        """Apply the settings page's form. Returns what changed.

        "logo" is a PNG data URL, "" to take it off, or missing to keep it.
        """
        data = {"name": sent.get("name"), "colour": sent.get("colour"),
                "logo": self.data.get("logo", "")}
        if "logo" in sent:
            data["logo"] = str(sent["logo"]).removeprefix(DATA_URL)
        before = self.data
        self.save(data)
        labels = {"name": "name", "colour": "accent colour", "logo": "logo"}
        return [label for key, label in labels.items() if before.get(key) != self.data.get(key)]

    def _logo_url(self):
        return f"/branding/logo.png?v={hashlib.sha256(self.logo).hexdigest()[:8]}"

    def page(self, path):
        """The rewritten text and its type for a page that carries the name, or None."""
        file = "index.html" if path == "/" else path.lstrip("/")
        kind = {"manifest.json": "application/manifest+json",
                "shell.js": "text/javascript"}.get(file)
        if kind is None and file.endswith(".html") and file in {p.name for p in WEB.glob("*.html")}:
            kind = "text/html"
        if kind is None or not self.data.keys() & {"name", "logo"}:
            return None
        text = (WEB / file).read_text(encoding="utf-8").replace(DEFAULT_NAME, self.name)
        if "logo" in self.data:
            if file == "manifest.json":
                manifest = json.loads(text)
                manifest["icons"] = [{"src": self._logo_url(), "sizes": "512x512",
                                      "type": "image/png", "purpose": "any"}]
                text = json.dumps(manifest)
            else:
                text = text.replace('href="/icon-192.png"', f'href="{self._logo_url()}"')
        return text, kind

    def css(self):
        rules = []
        colour = self.data.get("colour")
        if colour:
            rules.append(
                ':root, :root[data-theme="dark"] {\n'
                f"  --accent: {colour};\n"
                f"  --accent-hover: color-mix(in srgb, {colour} 82%, black);\n"
                f"  --tint: color-mix(in srgb, {colour} 14%, var(--surface));\n"
                f"  --tint-text: color-mix(in srgb, {colour} 60%, var(--text));\n"
                "}")
            red, green, blue = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
            if 0.299 * red + 0.587 * green + 0.114 * blue > 150:  # white would not read
                rules.append("button.primary { color: #111; }")
        if "logo" in self.data:
            rules.append(
                ".brand::before { width: 1.5rem; height: 1.5rem; border: 0; border-radius: 0; "
                f'box-shadow: none; background: url("{self._logo_url()}") center / contain no-repeat; }}')
        return "\n".join(rules) + "\n"
