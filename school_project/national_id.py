"""
National ID protection: AES-256-GCM, done in Python, so the key is never sent to the
database or written to its logs. Stored value = 12-byte random nonce + ciphertext + tag.
"""
import hashlib, os
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import config


def _cipher():
    return AESGCM(hashlib.sha256(config.require("DATA_KEY", 16).encode()).digest())


def encrypt(number):
    nonce = os.urandom(12)
    return nonce + _cipher().encrypt(nonce, number.encode(), None)


def decrypt(stored):
    """Returns the number, or None if there is none or the key is wrong."""
    if not stored:
        return None
    try:
        return _cipher().decrypt(stored[:12], stored[12:], None).decode()
    except (InvalidTag, ValueError):
        return None


def masked(stored):
    number = decrypt(stored)
    return f"{number[:1]}XXXXXX{number[-3:]}" if number else "-"
