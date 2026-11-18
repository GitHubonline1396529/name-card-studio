"""Domain errors that map to HTTP 4xx responses."""

from __future__ import annotations


class CardError(Exception):
    """An expected card-store error caused by user input or state."""


class CardNotFound(CardError):
    """The requested card or image does not exist."""


class TooManyImages(CardError):
    """A card would exceed the configured image limit."""


class UnsupportedImage(CardError):
    """The uploaded bytes are not a supported image."""
