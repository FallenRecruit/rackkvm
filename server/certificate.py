"""The HTTPS certificate, which can be replaced from the settings page.

The installer's certificate is in /etc, which the service cannot write. One
uploaded here is kept with the other state instead, as a single file holding
the certificate chain and its key, and is used in preference.
"""
import logging
import os
import ssl
import time

log = logging.getLogger("kvmd")


class Certificate:
    """`context` is what the server listens with. Each new connection is handed
    the current certificate, so a change needs no restart. (Loading into the
    listening context would not do: it keeps one certificate per key type, and
    could go on serving the old one.)"""

    def __init__(self, default_cert, default_key, uploaded):
        self.default, self.uploaded = (default_cert, default_key), uploaded
        self.current, self.path = _load(*self.default), default_cert
        if uploaded.exists():
            try:
                self.current, self.path = _load(uploaded), uploaded
            except (OSError, ssl.SSLError, ValueError) as error:
                log.error("uploaded certificate not used: %s", error)
        self.context = _load(*self.default)
        self.context.sni_callback = self._choose

    def _choose(self, connection, name, context):
        connection.context = self.current

    def describe(self):
        return {"uploaded": self.path == self.uploaded, **details(self.path)}

    def upload(self, certificate, key):
        """Check a PEM certificate chain and key, then switch to them."""
        if "BEGIN CERTIFICATE" not in certificate:
            raise ValueError("The certificate file is not a PEM certificate")
        if "PRIVATE KEY" not in key:
            raise ValueError("The key file is not a PEM private key")
        temporary = self.uploaded.with_suffix(".tmp")
        temporary.touch(mode=0o600)
        try:
            temporary.write_text(f"{certificate.strip()}\n{key.strip()}\n", encoding="utf-8")
            os.chmod(temporary, 0o600)
            try:
                context = _load(temporary)
                found = details(temporary)
            except (ssl.SSLError, ValueError):
                raise ValueError("Those files do not work together. Check that the key belongs "
                                 "to the certificate and has no passphrase.")
            if not found["starts"] <= time.time() < found["expires"]:
                raise ValueError("That certificate has expired or is not valid yet")
            temporary.replace(self.uploaded)
        finally:
            temporary.unlink(missing_ok=True)
        self.current, self.path = context, self.uploaded

    def use_default(self):
        context = _load(*self.default)
        self.uploaded.unlink(missing_ok=True)
        self.current, self.path = context, self.default[0]


def _load(certificate, key=None):
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    # A passphrase would otherwise be asked for on the terminal.
    context.load_cert_chain(certificate, key, password=lambda: "")
    return context


def details(path):
    """Names, issuer and dates of the first certificate in a PEM file."""
    found = ssl._ssl._test_decode_cert(str(path))  # CPython's own decoder
    name = lambda field: ", ".join(v for part in found.get(field, ()) for k, v in part
                                   if k in ("commonName", "organizationName"))
    return {
        "names": [value for _, value in found.get("subjectAltName", ())] or [name("subject")],
        "issuer": name("issuer"),
        "starts": ssl.cert_time_to_seconds(found["notBefore"]),
        "expires": ssl.cert_time_to_seconds(found["notAfter"]),
    }
