from __future__ import annotations

import base64
import hashlib
import hmac
import os
from typing import Tuple


PBKDF2_ITERS = 210_000


def _b64e(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def _b64d(s: str) -> bytes:
    return base64.b64decode(s.encode("ascii"))


def hash_pin(pin: str) -> Tuple[str, str]:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, PBKDF2_ITERS, dklen=32)
    return _b64e(salt), _b64e(dk)


def verify_pin(pin: str, salt_b64: str, hash_b64: str) -> bool:
    salt = _b64d(salt_b64)
    expected = _b64d(hash_b64)
    dk = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, PBKDF2_ITERS, dklen=32)
    return hmac.compare_digest(dk, expected)

