"""Sealing to a public key: whoever writes cannot read back.

Used by the audit journal and by the fine mode, each with its own key pair and
its own `info`, so that a message for one never opens as the other's.
"""

from __future__ import annotations

import base64
import os
from pathlib import Path

MIN_PASSPHRASE = 12


def b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def check_passphrase(passphrase: bytes) -> None:
    if len(passphrase) < MIN_PASSPHRASE:
        raise ValueError(f"the passphrase needs at least {MIN_PASSPHRASE} characters")


def _x25519():
    from cryptography.hazmat.primitives.asymmetric import x25519  # optional dependency

    return x25519


def new_private():
    return _x25519().X25519PrivateKey.generate()


def private_from(raw: bytes):
    return _x25519().X25519PrivateKey.from_private_bytes(raw)


def _box_key(shared: bytes, ephemeral: bytes, public: bytes, info: bytes) -> bytes:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    return HKDF(algorithm=hashes.SHA256(), length=32, salt=ephemeral + public,
                info=info).derive(shared)


def seal_to(public: bytes, plain: bytes, info: bytes) -> bytes:
    """Seal for the holder of the private key: a fresh key pair per message,
    whose private half is forgotten at once."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    eph = new_private()
    epub = eph.public_key().public_bytes_raw()
    key = _box_key(eph.exchange(_x25519().X25519PublicKey.from_public_bytes(public)),
                   epub, public, info)
    # The key serves once, so a fixed nonce is safe.
    return epub + AESGCM(key).encrypt(bytes(12), plain, info)


def open_with(private, blob: bytes, info: bytes) -> bytes:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    epub, body = blob[:32], blob[32:]
    shared = private.exchange(_x25519().X25519PublicKey.from_public_bytes(epub))
    key = _box_key(shared, epub, private.public_key().public_bytes_raw(), info)
    try:
        return AESGCM(key).decrypt(bytes(12), body, info)
    except InvalidTag as e:
        raise ValueError("this was not sealed for this key") from e


def make_key(path: Path, passphrase: bytes) -> bytes:
    """A new key pair, the private half written encrypted by its passphrase.
    Returns the public half."""
    from cryptography.hazmat.primitives import serialization as ser

    check_passphrase(passphrase)
    key = new_private()
    pem = key.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8,
                            ser.BestAvailableEncryption(passphrase))
    path.parent.mkdir(parents=True, exist_ok=True)
    # Never over an existing key: what it opens would be lost.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(pem)
    return key.public_key().public_bytes_raw()


def load_key(path: Path, passphrase: bytes):
    from cryptography.hazmat.primitives import serialization as ser

    try:
        key = ser.load_pem_private_key(path.read_bytes(), passphrase)
    except (ValueError, TypeError) as e:
        raise ValueError("wrong passphrase, or not an audit key") from e
    if not isinstance(key, _x25519().X25519PrivateKey):
        raise ValueError("not an audit key")
    return key
