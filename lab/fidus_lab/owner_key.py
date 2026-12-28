"""My own key: one passphrase, and one recovery key, for all that is sealed.

The computer keeps the public half, to which the fine mode and the audit
journal seal what they write, and the private half wrapped twice: by a
passphrase and by a recovery key. Either opens it; the keyring key does not.
Losing both loses what was sealed, by design.

At work the journal is sealed to an auditor's key instead (fidus_lab.audit).
"""

from __future__ import annotations

import base64
import json
import os
import re
import secrets
from pathlib import Path

from .sealbox import b64, check_passphrase, new_private, private_from

FORMAT = 1
# The key was first made by the fine mode: this name is part of what is
# authenticated, so changing it would lock out the keys that exist.
_INFO = b"fidusachates fine v1"
_CONSONANTS = "bdfgjklmnprstvz"
_VOWELS = "aeiou"


def new_passphrase() -> str:
    """Six groups of two syllables: about 75 bits, more than guessing against
    a slow derivation can reach, and still possible to type."""
    def syllable() -> str:
        return secrets.choice(_CONSONANTS) + secrets.choice(_VOWELS)

    return "-".join(syllable() + syllable() for _ in range(6))


def new_recovery() -> str:
    code = base64.b32encode(secrets.token_bytes(20)).decode("ascii")  # 160 bits
    return "-".join(code[i:i + 4] for i in range(0, 32, 4))


def _kek(secret: bytes, salt: bytes) -> bytes:
    import hashlib

    # About 128 MiB: it runs once per unlock, and slows down guessing on a copy.
    return hashlib.scrypt(secret, salt=salt, n=2 ** 17, r=8, p=1,
                          maxmem=256 * 1024 * 1024, dklen=32)


def _wrap(secret: bytes, raw: bytes) -> dict:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    salt, nonce = os.urandom(16), os.urandom(12)
    return {"salt": b64(salt), "nonce": b64(nonce),
            "key": b64(AESGCM(_kek(secret, salt)).encrypt(nonce, raw, _INFO))}


def _unwrap(secret: bytes, w: dict) -> bytes | None:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    d = {k: base64.b64decode(v) for k, v in w.items()}
    try:
        return AESGCM(_kek(secret, d["salt"])).decrypt(d["nonce"], d["key"], _INFO)
    except InvalidTag:
        return None


def _recovery_form(text: str) -> bytes:
    return re.sub(r"[^A-Z2-7]", "", text.upper()).encode("ascii")


class OwnerKey:
    """`<data>/key/key.json`."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.path = self.root / "key" / "key.json"
        old = self.root / "fine" / "key.json"  # where the first version kept it
        if old.exists() and not self.path.exists():
            self.path.parent.mkdir(mode=0o700, exist_ok=True)
            os.replace(old, self.path)

    @property
    def exists(self) -> bool:
        return self.path.exists()

    def _info(self) -> dict:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _save(self, info: dict) -> None:
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(info, fh)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self.path)

    @property
    def public(self) -> bytes:
        return base64.b64decode(self._info()["public"])

    def create(self, passphrase: bytes, recovery: str):
        """Make the key; returns its private half."""
        if self.exists:
            raise ValueError("a key already exists here")
        check_passphrase(passphrase)
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        private = new_private()
        raw = private.private_bytes_raw()
        self._save({"format": FORMAT, "public": b64(private.public_key().public_bytes_raw()),
                    "passphrase": _wrap(passphrase, raw),
                    "recovery": _wrap(_recovery_form(recovery), raw)})
        return private

    def open(self, secret: bytes):
        """The private half, from the passphrase or the recovery key."""
        info = self._info()
        raw = _unwrap(secret, info["passphrase"])
        if raw is None:
            code = _recovery_form(secret.decode("utf-8", errors="ignore"))
            raw = _unwrap(code, info["recovery"]) if len(code) == 32 else None
        if raw is None:
            raise ValueError("wrong passphrase or recovery key")
        return private_from(raw)

    def change_passphrase(self, secret: bytes, new: bytes) -> None:
        check_passphrase(new)
        raw = self.open(secret).private_bytes_raw()
        self._save(self._info() | {"passphrase": _wrap(new, raw)})

    def forget_if_unused(self) -> bool:
        """Delete the key once neither the fine mode nor a journal needs it."""
        if not self.exists:
            return False
        journal = self.root / "audit" / "journal.json"
        if (self.root / "fine" / "tag-key").exists() or (
                journal.exists() and json.loads(journal.read_text(encoding="utf-8"))["public"]
                == self._info()["public"]):
            return False
        self.path.unlink()
        return True
