"""Argon2id password hashing, constant-time verification, and password policy."""

from __future__ import annotations

import argon2
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

PASSWORD_MIN_LENGTH = 10
PASSWORD_MAX_LENGTH = 128

_HASHER = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
    type=argon2.Type.ID,
)

# Precomputed Argon2id dummy hash used to equalize response timing on unknown emails.
_DUMMY_HASH = _HASHER.hash("supportgpt-constant-time-dummy-password-value")


def validate_password_policy(password: str) -> str:
    """Enforce centralized password length and non-empty constraints."""
    if not password or not password.strip():
        raise ValueError("Password cannot be empty or whitespace only.")
    if len(password) < PASSWORD_MIN_LENGTH:
        raise ValueError(f"Password must be at least {PASSWORD_MIN_LENGTH} characters long.")
    if len(password) > PASSWORD_MAX_LENGTH:
        raise ValueError(f"Password must be {PASSWORD_MAX_LENGTH} characters or fewer.")
    return password


def hash_password(password: str) -> str:
    """Validate and hash password using Argon2id."""
    validate_password_policy(password)
    return _HASHER.hash(password)


def verify_password(plain_password: str, password_hash: str) -> tuple[bool, bool]:
    """Verify password in constant time. Returns (is_valid, needs_rehash)."""
    if not plain_password or len(plain_password) > PASSWORD_MAX_LENGTH:
        return (False, False)
    try:
        valid = _HASHER.verify(password_hash, plain_password)
        if not valid:
            return (False, False)
        return (True, _HASHER.check_needs_rehash(password_hash))
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return (False, False)


def verify_dummy_password(plain_password: str) -> None:
    """Run an Argon2id verification against a dummy hash to equalize failure timing."""
    verify_password(plain_password or "fallback-dummy", _DUMMY_HASH)
