"""Unit tests for browser-profile identity cryptography."""

from pathlib import Path
import sys

import pytest

CONTROL_PLANE = Path(__file__).resolve().parents[2] / "live-preview" / "control-plane"
sys.path.insert(0, str(CONTROL_PLANE))

from identity import (  # noqa: E402
    derive_device_token,
    digest,
    is_valid_bootstrap_key,
    parse_device_key_secret,
)


def test_accepts_url_safe_profile_keys_at_supported_lengths():
    assert is_valid_bootstrap_key("a" * 40)
    assert is_valid_bootstrap_key("Z_-" * 42 + "ab")
    assert is_valid_bootstrap_key("x" * 128)


@pytest.mark.parametrize("value", [None, "", "a" * 39, "a" * 129, "bad key", "a" * 39 + "!"])
def test_rejects_invalid_profile_keys(value):
    assert not is_valid_bootstrap_key(value)


def test_secret_parser_requires_at_least_256_bits_of_hex():
    secret = parse_device_key_secret("ab" * 32)
    assert len(secret) == 32
    assert parse_device_key_secret("CD" * 48) == bytes.fromhex("CD" * 48)


@pytest.mark.parametrize("value", ["", "ab" * 31, "gg" * 32, "a" * 65])
def test_secret_parser_rejects_weak_or_malformed_secrets(value):
    with pytest.raises(RuntimeError):
        parse_device_key_secret(value)


def test_cookie_token_is_stable_for_the_same_profile_and_secret():
    key = "profile_key_" + "A" * 40
    secret = bytes.fromhex("42" * 32)
    first = derive_device_token(key, secret)
    assert derive_device_token(key, secret) == first
    assert len(first) == 64
    assert all(char in "0123456789abcdef" for char in first)


def test_cookie_tokens_are_separated_by_profile_and_server_secret():
    key_a = "A" * 64
    key_b = "B" * 64
    secret_a = bytes.fromhex("11" * 32)
    secret_b = bytes.fromhex("22" * 32)
    assert derive_device_token(key_a, secret_a) != derive_device_token(key_b, secret_a)
    assert derive_device_token(key_a, secret_a) != derive_device_token(key_a, secret_b)


def test_database_digest_does_not_equal_the_raw_profile_key():
    key = "profile_key_" + "B" * 40
    hashed = digest(key)
    assert isinstance(hashed, bytes)
    assert len(hashed) == 32
    assert hashed != key.encode("utf-8")
