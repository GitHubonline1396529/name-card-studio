"""Render QR code PNGs for links extracted from a business card.

The decoder lives in `pipeline.qr`; this module only turns an already
extracted payload back into an image so the WebUI can show a scannable code
without asking the browser to open a WeChat friend link.
"""

from __future__ import annotations

import io

import qrcode
from qrcode.constants import ERROR_CORRECT_M


def render_qr_png(text: str, box_size: int = 8, border: int = 2) -> bytes:
    """Render one text payload as a PNG QR code.

    Args:
        text: Payload to encode, usually a WeChat friend link.
        box_size: Pixel size of one QR module.
        border: Quiet zone width in modules.

    Returns:
        Encoded PNG bytes.

    Raises:
        ValueError: If `text` is empty after stripping whitespace.
    """
    payload = text.strip()
    if not payload:
        raise ValueError("QR payload must not be empty")
    code = qrcode.QRCode(
        version=None,
        error_correction=ERROR_CORRECT_M,
        box_size=box_size,
        border=border,
    )
    code.add_data(payload)
    code.make(fit=True)
    image = code.make_image(fill_color="#111827", back_color="white")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
