"""Local QR recognition (zxing-cpp): decode all symbols and classify them.

Only personal and enterprise WeChat codes are kept. Design notes:

- Decoding uses the high-resolution rectified image; the 1600 px OCR copy is
  too small for codes around 2 cm wide.
- Every pass tries the adaptive binarizer first, then a global histogram and
  a fixed threshold when no WeChat code is valid; grain and uneven lighting
  can otherwise flip modules and fail the checksum on a readable symbol.
- Every code on the card is returned and classified by payload rather than by
  visual appearance.
- Group, official-account and plain URL codes are dropped; the remaining link
  is recorded without any network check or deduplication because
  `u.wechat.com` links expire and rotate.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

import cv2
import numpy as np
import zxingcpp

from .. import config

log = logging.getLogger(__name__)

FORMATS = zxingcpp.BarcodeFormat.QRCode | zxingcpp.BarcodeFormat.MicroQRCode
KEEP_KINDS = ("个人微信", "企业微信")

_PERSONAL_RE = re.compile(
    r"^https?://(?:u\.wechat\.com|u\.weixin\.qq\.com|weixin\.qq\.com/r)/", re.I
)
_GROUP_RE = re.compile(r"^https?://weixin\.qq\.com/g/", re.I)
_MP_RE = re.compile(r"^https?://mp\.weixin\.qq\.com/", re.I)
_WORK_RE = re.compile(r"^https?://[\w.-]*work\.weixin\.qq\.com/(.*)$", re.I)
_WXID_RE = re.compile(r"^wxid_[A-Za-z0-9_-]{4,}$", re.I)


@dataclass
class QRCode:
    """One decoded symbol, kept even when its payload fails validation.

    Attributes:
        text: Decoded payload, empty when the symbol could not be read.
        kind: Classification such as `个人微信` or `公众号`.
        valid: Whether decoding and checksum validation succeeded.
        fmt: Symbol format name reported by zxing-cpp.
    """

    text: str
    kind: str
    valid: bool
    fmt: str = ""

    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation of the code."""
        return {
            "text": self.text,
            "kind": self.kind,
            "valid": self.valid,
            "format": self.fmt,
        }


@dataclass
class QRScan:
    """All symbols found on one image.

    Attributes:
        codes: Every decoded symbol, valid or not.
    """

    codes: list[QRCode] = field(default_factory=list)

    @property
    def wechat(self) -> list[QRCode]:
        """Return the valid personal and enterprise WeChat codes."""
        return [c for c in self.codes if c.valid and c.kind in KEEP_KINDS]

    @property
    def undecoded(self) -> bool:
        """Return whether a symbol was detected but could not be decoded.

        Such cards need a manual scan, so the flag feeds the review reasons.
        """
        return any(not c.valid for c in self.codes)

    def to_dict(self) -> dict:
        """Return a JSON-serialisable summary of the scan."""
        return {
            "codes": [c.to_dict() for c in self.codes],
            "kept": len(self.wechat),
            "undecoded": self.undecoded,
        }


def classify(text: str) -> str:
    """Classify a QR payload by URL shape or WeChat ID.

    Args:
        text: Decoded payload of a symbol.

    Returns:
        A category label; anything unrecognised becomes `其它`.
    """
    t = (text or "").strip()
    if not t:
        return "其它"
    if _PERSONAL_RE.match(t):
        return "个人微信"
    if _WXID_RE.match(t):
        return "个人微信"
    if _GROUP_RE.match(t):
        return "微信群"
    if _MP_RE.match(t):
        return "公众号"
    m = _WORK_RE.match(t)
    if m:
        path = m.group(1).lower()
        if path.startswith("gm/"):
            return "企业微信群"
        if path.startswith(("wework_admin", "admin", "login", "qrconnect")):
            return "其它"
        return "企业微信"
    return "其它"


def _read_codes(img: np.ndarray, binarizer=None) -> list:
    """Run one decoder pass, optionally with a fixed binarizer."""
    options = {
        "formats": FORMATS,
        "try_rotate": True,
        "try_downscale": True,
        "try_invert": True,
        "return_errors": True,
    }
    if binarizer is not None:
        options["binarizer"] = binarizer
    try:
        return zxingcpp.read_barcodes(img, **options)
    except Exception as exc:  # 单次解码异常不应影响整批
        log.debug("QR decode failed: %s", exc)
        return []


def _has_wechat(results: list) -> bool:
    """Return whether a pass already produced a valid WeChat payload."""
    return any(
        item.valid and classify(item.text or "") in KEEP_KINDS
        for item in results
    )


def _read(img: np.ndarray) -> list:
    """Decode all symbols, retrying with other thresholds on failure.

    The adaptive local binarizer suits most photos, but grain and uneven
    lighting can flip modules and fail the checksum. Global histogram and
    fixed-threshold passes cost a few milliseconds and recover such cards.
    """
    results: list = []
    fallbacks = (
        None,
        zxingcpp.Binarizer.GlobalHistogram,
        zxingcpp.Binarizer.FixedThreshold,
    )
    for binarizer in fallbacks:
        results += _read_codes(img, binarizer)
        if _has_wechat(results):
            break
    return results


def _collect(results: list) -> list[QRCode]:
    out: list[QRCode] = []
    for item in results:
        text = (item.text or "").strip()
        valid = bool(item.valid)
        fmt = str(item.format).rsplit(".", 1)[-1]
        out.append(
            QRCode(
                text=text,
                kind=classify(text) if (valid and text) else "未知",
                valid=valid,
                fmt=fmt,
            )
        )
    return out


def _merge(base: list[QRCode], extra: list[QRCode]) -> list[QRCode]:
    """Merge rounds of decoding so one successful read wins over failures."""
    index: dict[str, QRCode] = {}
    for code in base + extra:
        key = code.text or f"__invalid_{code.fmt}_{len(index)}"
        existing = index.get(key)
        if existing is None or (code.valid and not existing.valid):
            index[key] = code
    return list(index.values())


def _tiles(
    img: np.ndarray, grid: int = 2, overlap: float = 0.12
) -> list[np.ndarray]:
    h, w = img.shape[:2]
    oh, ow = int(h * overlap), int(w * overlap)
    tiles: list[np.ndarray] = []
    for r in range(grid):
        for c in range(grid):
            y0 = max(0, r * h // grid - oh)
            y1 = min(h, (r + 1) * h // grid + oh)
            x0 = max(0, c * w // grid - ow)
            x1 = min(w, (c + 1) * w // grid + ow)
            if y1 - y0 < 40 or x1 - x0 < 40:
                continue
            tiles.append(img[y0:y1, x0:x1])
    return tiles


def _upscale(
    tile: np.ndarray, target: int = config.QR_TILE_TARGET
) -> np.ndarray:
    h, w = tile.shape[:2]
    longest = max(h, w)
    if longest >= target:
        return tile
    scale = target / longest
    return cv2.resize(
        tile, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC
    )


def scan(img: np.ndarray | None, max_side: int = config.QR_MAX_SIDE) -> QRScan:
    """Decode every QR symbol on an image.

    The full image is tried first; only when no WeChat code is found does the
    scan fall back to overlapping tiles upscaled for small symbols.

    Args:
        img: BGR image, usually the high-resolution rectified copy.
        max_side: Longest side allowed before the image is downscaled.

    Returns:
        All symbols found, including ones that failed to decode.
    """
    if img is None or getattr(img, "size", 0) == 0:
        return QRScan()

    h, w = img.shape[:2]
    if max(h, w) > max_side:
        scale = max_side / max(h, w)
        img = cv2.resize(
            img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA
        )

    codes = _collect(_read(img))
    if any(c.valid and c.kind in KEEP_KINDS for c in codes):
        return QRScan(codes=codes)

    for tile in _tiles(img):
        codes = _merge(codes, _collect(_read(_upscale(tile))))
        if any(c.valid and c.kind in KEEP_KINDS for c in codes):
            break

    return QRScan(codes=codes)


def fill_record(record: dict[str, str], result: QRScan) -> list[str]:
    """Write the WeChat codes into a field record.

    Args:
        record: Field values to update in place.
        result: Scan result for the card.

    Returns:
        Review reasons for codes that were detected but not decoded.
    """
    reasons: list[str] = []
    wc = result.wechat
    if wc:
        kinds: list[str] = []
        for code in wc:
            if code.kind not in kinds:
                kinds.append(code.kind)
        record["qr_wx_type"] = "+".join(kinds)
        # 类型已经单独存在 qr_wx_type 里，链接本身不要再带中文前缀
        record["qr_wx"] = "\n".join(c.text for c in wc)
    if result.undecoded and not wc:
        reasons.append("检测到二维码但无法解码，建议人工扫一下")
    return reasons
