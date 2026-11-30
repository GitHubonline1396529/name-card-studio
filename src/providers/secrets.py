"""Encrypt and decrypt provider API keys with a user-bound master key."""

from __future__ import annotations

import base64
import contextlib
import logging
import os
from pathlib import Path

from .. import config

log = logging.getLogger(__name__)

TOKEN_PREFIX = "fernet:v1:"
KEYRING_SERVICE = "name-card-studio"
LEGACY_KEYRING_SERVICE = "name-card-ocr"
KEYRING_USER = "provider-master-key"
ENV_KEY = "NAME_CARD_MASTER_KEY"


class SecretError(RuntimeError):
    """Raised when encryption is unavailable or a key cannot be loaded."""


def key_hint(plaintext: str) -> str:
    """Return a short masked suffix for display.

    Args:
        plaintext: Plain API key.

    Returns:
        A masked hint such as `…abcd`, or an empty string.
    """
    text = plaintext.strip()
    return f"…{text[-4:]}" if len(text) >= 4 else ""


def _fernet():
    try:
        from cryptography.fernet import Fernet
    except Exception as exc:  # pragma: no cover - optional dependency
        raise SecretError("缺少 cryptography，无法加密 API Key") from exc
    return Fernet


class SecretBox:
    """Load a Fernet key from the keyring or a user-bound key file.

    Attributes:
        key_path: Fallback key file path.
        use_keyring: Whether to try the OS keychain first.
    """

    def __init__(
        self,
        key_path: Path | None = None,
        *,
        use_keyring: bool | None = None,
    ):
        """Create a secret box.

        Args:
            key_path: Fallback key file; defaults to the user config dir.
            use_keyring: Whether to try the OS keychain before the file.
                `None` reads `NAME_CARD_DISABLE_KEYRING`.
        """
        self.key_path = key_path or config.MASTER_KEY_PATH
        if use_keyring is None:
            disabled = os.getenv("NAME_CARD_DISABLE_KEYRING", "").strip()
            use_keyring = disabled.lower() not in {"1", "true", "yes", "on"}
        self.use_keyring = use_keyring
        self._key: bytes | None = None
        self._scheme = ""

    @property
    def scheme(self) -> str:
        """Return the active key source name."""
        return self._scheme or "none"

    @property
    def available(self) -> bool:
        """Return whether encryption can be used."""
        try:
            self._load_key()
            return True
        except Exception as exc:
            log.warning("API key encryption is unavailable: %s", exc)
            return False

    def _from_env(self) -> bytes | None:
        raw = os.getenv(ENV_KEY, "").strip()
        if not raw:
            return None
        try:
            return raw.encode("ascii")
        except UnicodeEncodeError as exc:
            raise SecretError(f"{ENV_KEY} 不是有效的 Fernet 密钥") from exc

    def _from_keyring(self) -> bytes | None:
        if not self.use_keyring:
            return None
        try:
            import keyring
        except Exception:
            return None
        try:
            stored = keyring.get_password(KEYRING_SERVICE, KEYRING_USER)
            if not stored:
                stored = keyring.get_password(
                    LEGACY_KEYRING_SERVICE,
                    KEYRING_USER,
                )
                if stored:
                    keyring.set_password(
                        KEYRING_SERVICE,
                        KEYRING_USER,
                        stored,
                    )
            if stored:
                return stored.encode("ascii")
            generated = _fernet().generate_key()
            keyring.set_password(
                KEYRING_SERVICE,
                KEYRING_USER,
                generated.decode("ascii"),
            )
            return generated
        except Exception as exc:
            log.info(
                "OS keyring unavailable, falling back to a key file: %s", exc
            )
            return None

    def _from_file(self) -> bytes | None:
        try:
            if self.key_path.exists():
                return (
                    self.key_path.read_text(encoding="ascii")
                    .strip()
                    .encode("ascii")
                )
        except OSError:
            return None
        return None

    def _write_file(self, key: bytes) -> None:
        self.key_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.key_path.with_suffix(".tmp")
        tmp.write_text(key.decode("ascii"), encoding="ascii")
        os.replace(tmp, self.key_path)
        if os.name != "nt":
            with contextlib.suppress(OSError):
                self.key_path.chmod(0o600)

    def _load_key(self) -> bytes:
        if self._key is not None:
            return self._key
        key = self._from_env()
        if key:
            self._scheme = "env"
            self._key = key
            return key
        key = self._from_keyring()
        if key:
            self._scheme = "keyring"
            self._key = key
            return key
        key = self._from_file()
        if key:
            self._scheme = "file"
            self._key = key
            return key
        key = _fernet().generate_key()
        self._write_file(key)
        self._scheme = "file"
        self._key = key
        return key

    def encrypt(self, plaintext: str) -> str:
        """Encrypt a plaintext API key.

        Args:
            plaintext: Key entered in the WebUI or migration script.

        Returns:
            A token prefixed with `fernet:v1:`.

        Raises:
            SecretError: If encryption is unavailable.
        """
        fernet = _fernet()
        try:
            token = fernet(self._load_key()).encrypt(plaintext.encode())
        except Exception as exc:
            raise SecretError("加密 API Key 失败") from exc
        return TOKEN_PREFIX + token.decode("ascii")

    def decrypt(self, token: str) -> str:
        """Decrypt a token produced by `encrypt`.

        Args:
            token: Value stored in `api_key_enc`.

        Returns:
            The plaintext API key.

        Raises:
            SecretError: If the token is invalid or the key changed.
        """
        if not token.startswith(TOKEN_PREFIX):
            raise SecretError("未知的 API Key 加密格式")
        fernet = _fernet()
        try:
            raw = token[len(TOKEN_PREFIX) :].encode("ascii")
            return fernet(self._load_key()).decrypt(raw).decode()
        except Exception as exc:
            raise SecretError("解密 API Key 失败") from exc

    def export_key(self) -> str:
        """Return the active master key as a base64 string.

        Returns:
            A Fernet-compatible key useful for the environment override.
        """
        return self._load_key().decode("ascii")


def generate_key() -> str:
    """Return a new random Fernet key as text.

    Returns:
        URL-safe base64 key.
    """
    return _fernet().generate_key().decode("ascii")


def decode_key(text: str) -> bytes:
    """Validate and decode a Fernet key.

    Args:
        text: URL-safe base64 key.

    Returns:
        Raw key bytes.

    Raises:
        SecretError: If the value is empty or invalid.
    """
    try:
        return base64.urlsafe_b64decode(text.encode("ascii"))
    except Exception as exc:
        raise SecretError("主密钥格式不正确") from exc
