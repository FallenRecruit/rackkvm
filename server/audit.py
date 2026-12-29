"""Who changed what on the settings pages: one JSON object per line.

Nothing on the web pages can edit or clear it, and a factory reset or restore
leaves it in place (and is itself recorded). Passwords and keys never go in.
"""
import json
import logging
import os
import time

log = logging.getLogger("kvmd")
KEEP = 2000           # entries left after trimming
TRIM_AT = 1_000_000   # bytes


class Audit:
    def __init__(self, path):
        self.path = path

    def record(self, email, address, action):
        entry = {"time": int(time.time()), "user": email, "address": address, "action": action}
        log.info("audit: %s from %s: %s", email, address, action)
        try:
            with open(os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600),
                      "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
            if self.path.stat().st_size > TRIM_AT:
                temporary = self.path.with_suffix(".tmp")
                temporary.write_text("".join(f"{line}\n" for line in self._lines()[-KEEP:]),
                                     encoding="utf-8")
                os.chmod(temporary, 0o600)
                temporary.replace(self.path)
        except OSError as error:  # the change itself has already happened
            log.error("could not write the audit log: %s", error)

    def recent(self, count=500):
        """Newest first."""
        entries = []
        for line in reversed(self._lines()[-count:]):
            try:
                entries.append(json.loads(line))
            except ValueError:
                pass  # half a line from a power cut
        return entries

    def _lines(self):
        try:
            return self.path.read_text(encoding="utf-8", errors="replace").splitlines()
        except FileNotFoundError:
            return []
