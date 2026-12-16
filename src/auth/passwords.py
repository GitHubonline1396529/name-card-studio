"""Password hashing built on :func:`hashlib.scrypt`.

Stored hashes describe their own parameters, so they can be migrated later
without invalidating existing credentials. The format is
``scrypt$n$r$p$salt$hash`` with base64-encoded salt and digest.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import secrets

from .. import messages
from .errors import AuthError

ALGORITHM = "scrypt"
SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SALT_BYTES = 16
KEY_BYTES = 32
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 256
_MAX_MEMORY = 64 * 1024 * 1024


def validate_password(password: str) -> None:
    """Reject passwords outside the accepted length range.

    Args:
        password: Plain-text password to check.

    Raises:
        AuthError: If the password is too short or too long.
    """
    if len(password) < MIN_PASSWORD_LENGTH:
        raise AuthError(
            messages.AUTH_PASSWORD_TOO_SHORT.format(length=MIN_PASSWORD_LENGTH)
        )
    if len(password) > MAX_PASSWORD_LENGTH:
        raise AuthError(
            messages.AUTH_PASSWORD_TOO_LONG.format(length=MAX_PASSWORD_LENGTH)
        )


def hash_password(password: str) -> str:
    """Hash a password with a fresh random salt.

    Args:
        password: Plain-text password; its length is validated first.

    Returns:
        A self-describing scrypt string safe to store on disk.

    Raises:
        AuthError: If the password fails length validation.
    """
    validate_password(password)
    salt = secrets.token_bytes(SALT_BYTES)
    digest = _derive(password, salt, SCRYPT_N, SCRYPT_R, SCRYPT_P, KEY_BYTES)
    return "$".join(
        (
            ALGORITHM,
            str(SCRYPT_N),
            str(SCRYPT_R),
            str(SCRYPT_P),
            base64.b64encode(salt).decode("ascii"),
            base64.b64encode(digest).decode("ascii"),
        )
    )


def burn_password_check(password: str) -> None:
    """Spend the same scrypt cost as a real check without a stored hash.

    Used when a login name does not exist so the response time does not
    reveal which accounts are real.

    Args:
        password: Plain-text password supplied by the user.
    """
    salt = bytes(SALT_BYTES)
    try:
        _derive(password, salt, SCRYPT_N, SCRYPT_R, SCRYPT_P, KEY_BYTES)
    except (ValueError, MemoryError):
        return


def verify_password(password: str, encoded: str) -> bool:
    """Check a plain-text password against a stored hash.

    Malformed or unsupported hashes return ``False`` instead of raising so a
    corrupted row cannot crash the login route.

    Args:
        password: Plain-text password supplied by the user.
        encoded: Stored scrypt string.

    Returns:
        Whether the password matches the stored digest.
    """
    parts = (encoded or "").split("$")
    if len(parts) != 6 or parts[0] != ALGORITHM:
        return False
    try:
        n = int(parts[1])
        r = int(parts[2])
        p = int(parts[3])
        salt = base64.b64decode(parts[4], validate=True)
        expected = base64.b64decode(parts[5], validate=True)
    except (ValueError, binascii.Error):
        return False
    if n < 2 or r < 1 or p < 1 or not salt or not expected:
        return False
    try:
        actual = _derive(password, salt, n, r, p, len(expected))
    except (ValueError, MemoryError):
        return False
    return hmac.compare_digest(actual, expected)


def _derive(
    password: str,
    salt: bytes,
    n: int,
    r: int,
    p: int,
    length: int,
) -> bytes:
    """Derive a scrypt digest with a bounded memory budget."""
    return hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        dklen=length,
        maxmem=_MAX_MEMORY,
    )
