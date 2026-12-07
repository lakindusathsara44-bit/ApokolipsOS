"""Cryptographic primitives for browser-profile device identity."""

from __future__ import annotations

import hashlib
import hmac
import re

_BOOTSTRAP_KEY = re.compile(r"^[A-Za-z0-9_-]{40,128}$")
_SECRET_HEX = re.compile(r"^[0-9a-fA-F]+$")


def is_valid_bootstrap_key(value: str | None) -> bool:
    return isinstance(value, str) and _BOOTSTRAP_KEY.fullmatch(value) is not None


def parse_device_key_secret(value: str) -> bytes:
    """Parse a stable server-only hex secret containing at least 256 bits."""
    if (
        not isinstance(value, str)
        or len(value) < 64
        or len(value) % 2 != 0
        or _SECRET_HEX.fullmatch(value) is None
    ):
        raise RuntimeError(
            "APOKOLIPS_DEVICE_KEY_SECRET must be at least 64 hexadecimal characters"
        )
    secret = bytes.fromhex(value)
    if len(secret) < 32:
        raise RuntimeError("APOKOLIPS_DEVICE_KEY_SECRET must contain at least 256 bits")
    return secret


def digest(value: str) -> bytes:
    return hashlib.sha256(value.encode("utf-8")).digest()


def derive_device_token(bootstrap_key: str, secret: bytes) -> str:
    """Derive a stable HttpOnly cookie token without storing the raw profile key."""
    if not is_valid_bootstrap_key(bootstrap_key):
        raise ValueError("Invalid browser-profile bootstrap key")
    if not isinstance(secret, bytes) or len(secret) < 32:
        raise ValueError("Device-key secret must contain at least 256 bits")
    message = b"apokolips-device-cookie:v1:" + bootstrap_key.encode("ascii")
    return hmac.new(secret, message, hashlib.sha256).hexdigest()
