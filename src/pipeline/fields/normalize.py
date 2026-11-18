"""Contact-value normalization shared by rule extraction and merging."""

from __future__ import annotations

import re
import unicodedata

# 全角数字/常见全角符号统一成半角（NFKC 已覆盖大部分，这里补数字兜底）
_FW = str.maketrans("０１２３４５６７８９", "0123456789")

MOBILE_RE = re.compile(r"(?<!\d)(?:\+?86[\s-]?)?(1[3-9](?:[\s-]?\d){9})(?!\d)")
LANDLINE_RE = re.compile(r"(?<!\d)(0\d{2,3}(?:[\s-]?\d){7,8})(?!\d)")
INTL_LANDLINE_RE = re.compile(
    r"(?<!\d)\+?86[\s-]?0?\d{2,3}(?:[\s-]?\d){7,8}(?!\d)"
)
HOTLINE_RE = re.compile(r"(?<!\d)([48]00[\s-]?\d{3}[\s-]?\d{4})(?!\d)")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
URL_RE = re.compile(
    r"(?<![@\w.\-/])((?:https?://)?(?:www\.)?"
    r"[A-Za-z0-9](?:[A-Za-z0-9\-]*[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9\-]+)+(?:/[^\s，。；、）】]*)?)"
)

# 名片上的网址 TLD 白名单：避免把邮箱的 "emily.chen" 误当成域名
TLD_WHITELIST = {
    "com",
    "cn",
    "net",
    "org",
    "edu",
    "gov",
    "mil",
    "info",
    "biz",
    "name",
    "mobi",
    "io",
    "ai",
    "co",
    "me",
    "tv",
    "cc",
    "xyz",
    "top",
    "tech",
    "design",
    "site",
    "online",
    "shop",
    "store",
    "vip",
    "club",
    "studio",
    "art",
    "dev",
    "app",
    "cloud",
    "hk",
    "tw",
    "mo",
    "sg",
    "jp",
    "kr",
    "us",
    "uk",
    "de",
    "fr",
    "au",
    "ca",
    "ru",
    "公司",
    "中国",
    "网络",
}

EMAIL_DOMAIN_FIX = {
    "gmai1.com": "gmail.com",
    "gmail.c0m": "gmail.com",
    "gmail.co": "gmail.com",
    "qq.c0m": "qq.com",
    "163.c0m": "163.com",
    "126.c0m": "126.com",
    "hotmai1.com": "hotmail.com",
    "out1ook.com": "outlook.com",
    "0utlook.com": "outlook.com",
    "yahoo.c0m": "yahoo.com",
    "sina.c0m": "sina.com",
    "foxmai1.com": "foxmail.com",
}


def normalize_text(text: str) -> str:
    """Normalize width and common OCR punctuation before rule matching."""
    s = unicodedata.normalize("NFKC", text or "")
    s = s.translate(_FW)
    s = s.replace("©", "@").replace("（", "(").replace("）", ")")
    s = (
        s.replace("：", ":")
        .replace("—", "-")
        .replace("－", "-")
        .replace("–", "-")
    )
    return s


def flatten(text: str) -> str:
    """Replace newlines with spaces so split phone/email lines rejoin."""
    return re.sub(r"\s+", " ", normalize_text(text)).strip()


def digits_only(s: str) -> str:
    """Return only the decimal digits of `s`."""
    return re.sub(r"\D", "", s or "")


def normalize_mobile(raw: str) -> str | None:
    """Normalize a mainland mobile number or return `None`."""
    d = digits_only(raw)
    if len(d) == 13 and d.startswith("086"):
        d = d[3:]
    if len(d) == 13 and d.startswith("86"):
        d = d[2:]
    if len(d) == 11 and d[0] == "1" and d[1] in "3456789":
        return d
    return None


def normalize_landline(raw: str) -> str | None:
    """Normalize a landline or hotline number or return `None`."""
    d = digits_only(raw)
    had_86 = False
    if len(d) in (12, 13) and d.startswith("86"):
        d = d[2:]
        had_86 = True
    if had_86 and len(d) == 10 and not d.startswith("0"):
        # +86 21 6677 5102 这种省略了前导 0 的写法
        d = "0" + d
    if 10 <= len(d) <= 12 and d.startswith("0"):
        # 区号 3~4 位，号码 7~8 位
        for area_len in (3, 4):
            if len(d) - area_len in (7, 8):
                return f"{d[:area_len]}-{d[area_len:]}"
    if len(d) == 11 and d.startswith("0"):
        d = d[1:]
    if len(d) == 10 and d[:3] in {"400", "800"}:
        return f"{d[:3]}-{d[3:6]}-{d[6:]}"
    return None


def normalize_hotline(raw: str) -> str | None:
    """Normalize a 400/800 hotline number or return `None`."""
    d = digits_only(raw)
    if len(d) == 11 and d.startswith("0"):
        d = d[1:]
    if len(d) == 10 and d[:3] in {"400", "800"}:
        return f"{d[:3]}-{d[3:6]}-{d[6:]}"
    return None


def fix_email(raw: str) -> str | None:
    """Repair common OCR damage in an email address."""
    s = normalize_text(raw).strip().strip(".,;:，。；：<>()[]《》")
    s = re.sub(r"\s+", "", s)
    s = s.replace("(at)", "@").replace("[at]", "@").replace("[AT]", "@")
    if s.count("@") != 1:
        return None
    local, domain = s.split("@")
    if not local or not domain or "." not in domain:
        return None
    domain = domain.lower()
    if domain in EMAIL_DOMAIN_FIX:
        domain = EMAIL_DOMAIN_FIX[domain]
    local = local.strip(".-_")
    domain = domain.strip(".-_")
    email = f"{local}@{domain}"
    if not EMAIL_RE.fullmatch(email):
        return None
    return email


def normalize_url(raw: str) -> str | None:
    """Normalize a business-card website or return `None`."""
    s = normalize_text(raw).strip().strip(".,;:，。；：()[]<>《》\"'")
    if "@" in s:
        return None
    explicit = bool(re.match(r"^https?://", s, re.I)) or s.lower().startswith(
        "www."
    )
    s = re.sub(r"^https?://", "", s, flags=re.I)
    s = re.sub(r"^www\.", "", s, flags=re.I)
    s = s.rstrip("/")
    host, _, path = s.partition("/")
    if "." not in host:
        return None
    if re.fullmatch(r"[\d.]+", host):
        return None
    tld = host.rsplit(".", 1)[-1].lower()
    if tld not in TLD_WHITELIST:
        return None
    if not explicit and tld in {
        "jpg",
        "jpeg",
        "png",
        "gif",
        "bmp",
        "pdf",
        "doc",
        "docx",
        "xls",
        "xlsx",
    }:
        return None
    host = host.lower()
    return f"{host}/{path}" if path else host


def dedupe(items: list[str]) -> list[str]:
    """Case-insensitively deduplicate while preserving order."""
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        key = item.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def label_scoped(pattern: re.Pattern[str], text: str) -> list[str]:
    """Return the first capture group of every match in `text`."""
    return [match.group(1) for match in pattern.finditer(text)]
