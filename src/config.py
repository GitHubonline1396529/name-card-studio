"""Global paths, field definitions, thresholds and app YAML loading.

Changing field order, Excel headers or thresholds only requires edits here.
`FIELDS`, `EXPORT_HEADERS` and the status labels are a compatibility contract
shared with `meta.json` and the exported workbook, so treat them as stable.
Provider settings live in `config/providers.yaml` and are loaded by
`src.providers`.
"""

from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from ruamel.yaml import YAML

BASE_DIR = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------- 配置路径
CONFIG_DIR = BASE_DIR / "config"
APP_CONFIG_PATH = CONFIG_DIR / "app.yaml"
APP_CONFIG_DEFAULT_PATH = CONFIG_DIR / "app.default.yaml"
PROVIDERS_PATH = CONFIG_DIR / "providers.yaml"
PROVIDERS_DEFAULT_PATH = CONFIG_DIR / "providers.default.yaml"
PROVIDERS_EXAMPLE_PATH = CONFIG_DIR / "providers.example.yaml"


APP_DIR_NAME = "name-card-studio"
LEGACY_APP_DIR_NAMES = ("name_card_ocr", "name-card-ocr")


def _platform_config_root() -> Path:
    if os.name == "nt":
        root = os.getenv("APPDATA")
        return Path(root or Path.home() / "AppData" / "Roaming")
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support"
    root = os.getenv("XDG_CONFIG_HOME")
    return Path(root or Path.home() / ".config")


def _user_config_dir() -> Path:
    root = _platform_config_root()
    current = root / APP_DIR_NAME
    if current.exists():
        return current
    for name in LEGACY_APP_DIR_NAMES:
        legacy = root / name
        if legacy.exists():
            return legacy
    return current


SECRET_DIR = _user_config_dir()
MASTER_KEY_PATH = SECRET_DIR / "master.key"


WEB_MODES = ("local", "proxy")
WEB_MODE_LABELS = {
    "local": "本机使用",
    "proxy": "反向代理/公网",
}
ANY_HOSTS = frozenset({"0.0.0.0", "::", "*"})


def bind_host_for_mode(mode: str) -> str:
    """Return the bind address that belongs to a WebUI mode.

    `local` listens on every interface so `su` can start LAN broadcast from the
    WebUI after the server is already running; non-local clients are still
    rejected until that switch is enabled. `proxy` keeps the loopback address
    because an external Caddy or tunnel owns the public entry point.

    Args:
        mode: One of `local` or `proxy`.

    Returns:
        `0.0.0.0` for `local`, `127.0.0.1` for `proxy`.
    """
    return "0.0.0.0" if mode == "local" else "127.0.0.1"


@dataclass(frozen=True)
class WebConfig:
    """WebUI bind settings.

    Attributes:
        mode: User-facing profile: `local` or `proxy`.
        port: Port the server listens on.
        auto_open: Whether to open a browser when the server starts.
        theme: Default WebUI theme: `light`, `dark` or `auto`.
        trusted_proxies: Comma-separated IPs, CIDRs or `*` whose forwarded
            headers uvicorn may trust. Defaults to the loopback proxy.
    """

    mode: str = "local"
    port: int = 8765
    auto_open: bool = True
    theme: str = "auto"
    trusted_proxies: str = "127.0.0.1"

    @property
    def bind_host(self) -> str:
        """Return the bind address derived from `mode`."""
        return bind_host_for_mode(self.mode)

    @property
    def host(self) -> str:
        """Backward-compatible alias of :attr:`bind_host`."""
        return self.bind_host


@dataclass(frozen=True)
class UploadConfig:
    """Client-side image compression defaults for phone uploads.

    Attributes:
        max_side: Longest edge after compression; `0` disables resizing.
        jpeg_quality: JPEG quality between 0.4 and 1.0.
    """

    max_side: int = 2400
    jpeg_quality: float = 0.85


@dataclass(frozen=True)
class PromptConfig:
    """Prompt resource settings.

    Attributes:
        language: Directory name under `config/prompts/`.
    """

    language: str = "zh"


@dataclass(frozen=True)
class ExtractionConfig:
    """Semantic field extraction settings.

    Attributes:
        preferred_language: Language whose printed variant wins when a card
            shows the same field in several languages. Empty means "follow
            `prompts.language`".
    """

    preferred_language: str = ""


@dataclass(frozen=True)
class AuthConfig:
    """Login and session settings.

    Attributes:
        session_ttl_hours: Lifetime of a server-side session in hours.
        cookie_name: Name of the session cookie set by the WebUI.
        login_pair_limit: Failures allowed per address and login name.
        login_pair_window_seconds: Counting window for the address pair.
        login_pair_lock_seconds: Lockout after the address pair limit.
        login_account_limit: Failures allowed per login name.
        login_account_window_seconds: Counting window for the account.
        login_account_lock_seconds: Lockout after the account limit.
        login_ip_limit: Failures allowed per source address.
        login_ip_window_seconds: Counting window for the source address.
        login_ip_lock_seconds: Lockout after the source address limit.
    """

    session_ttl_hours: int = 12
    cookie_name: str = "ncs_session"
    login_pair_limit: int = 5
    login_pair_window_seconds: int = 300
    login_pair_lock_seconds: int = 300
    login_account_limit: int = 20
    login_account_window_seconds: int = 1800
    login_account_lock_seconds: int = 900
    login_ip_limit: int = 100
    login_ip_window_seconds: int = 600
    login_ip_lock_seconds: int = 600


@dataclass(frozen=True)
class AppConfig:
    """Global application configuration loaded from `config/app.yaml`.

    Attributes:
        web: WebUI settings.
        prompts: Prompt resource settings.
        extraction: Semantic field extraction settings.
        auth: Login and session settings.
        upload: Phone upload compression settings.
    """

    web: WebConfig = WebConfig()
    prompts: PromptConfig = PromptConfig()
    extraction: ExtractionConfig = ExtractionConfig()
    auth: AuthConfig = AuthConfig()
    upload: UploadConfig = UploadConfig()

    def effective_language(self) -> str:
        """Return the field language used for prompts and review checks.

        Returns:
            `extraction.preferred_language` when set, otherwise the prompt
            language, with `zh` as the final fallback.
        """
        return (
            (
                self.extraction.preferred_language
                or self.prompts.language
                or "zh"
            )
            .strip()
            .lower()
        )


DEFAULT_APP_CONFIG = AppConfig()
WEB_THEMES = {"light", "dark", "auto"}


def _yaml_loader() -> YAML:
    yaml = YAML(typ="safe")
    yaml.version = (1, 2)
    return yaml


def _mode_from_web(web: dict) -> str:
    """Resolve a WebUI mode, accepting the legacy `host` key.

    Args:
        web: Parsed `web` mapping from `app.yaml`.

    Returns:
        A valid mode; unknown values fall back to `local`.
    """
    raw_mode = web.get("mode")
    mode = str(raw_mode or "").strip().lower()
    if mode in WEB_MODES:
        return mode
    # `lan` was a persisted mode in an earlier iteration. It must never turn
    # into an automatic LAN listener again; the switch is enabled from the
    # WebUI, not loaded from configuration.
    if mode == "lan" or raw_mode not in (None, ""):
        return "local"
    # Legacy `web.host` is informational only. Even a non-loopback value maps
    # to the local mode; `--host` is the only way to bind a specific address.
    return "local"


def _quality(value, default: float) -> float:
    """Return a bounded JPEG quality value."""
    if isinstance(value, bool):
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return round(min(max(number, 0.4), 1.0), 2)


def _bounded_int(value, default: int, low: int, high: int) -> int:
    """Return an integer clamped to `[low, high]`, or `default` when invalid.

    Args:
        value: Raw YAML value.
        default: Fallback used for missing, malformed or boolean values.
        low: Smallest accepted value.
        high: Largest accepted value.

    Returns:
        The parsed integer, clamped to the accepted range.
    """
    if isinstance(value, bool):
        return default
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return min(max(number, low), high)


def load_app_config(path: Path | None = None) -> AppConfig:
    """Load `config/app.yaml`, falling back to the tracked default.

    Args:
        path: Optional override used by tests.

    Returns:
        Parsed settings; invalid or missing files yield safe defaults.
    """
    runtime = path or APP_CONFIG_PATH
    candidates = [runtime, APP_CONFIG_DEFAULT_PATH]
    for candidate in candidates:
        if not candidate.exists():
            continue
        try:
            with candidate.open("r", encoding="utf-8") as handle:
                data = _yaml_loader().load(handle) or {}
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        web = data.get("web") or {}
        prompts = data.get("prompts") or {}
        extraction = data.get("extraction") or {}
        auth = data.get("auth") or {}
        upload = data.get("upload") or {}
        if (
            not isinstance(web, dict)
            or not isinstance(prompts, dict)
            or not isinstance(extraction, dict)
            or not isinstance(auth, dict)
            or not isinstance(upload, dict)
        ):
            continue
        try:
            port = int(web.get("port", 8765))
        except (TypeError, ValueError):
            port = 8765
        auto_open = web.get("auto_open", True)
        if not isinstance(auto_open, bool):
            auto_open = str(auto_open).strip().lower() in {
                "1",
                "true",
                "yes",
                "on",
                "y",
            }
        theme = str(web.get("theme") or "auto").strip().lower()
        if theme not in WEB_THEMES:
            theme = "auto"
        try:
            session_ttl = int(auth.get("session_ttl_hours", 12))
        except (TypeError, ValueError):
            session_ttl = 12
        session_ttl = min(max(session_ttl, 1), 720)
        cookie_name = str(auth.get("cookie_name") or "ncs_session").strip()
        trusted_proxies = (
            str(web.get("trusted_proxies") or "127.0.0.1").strip()
            or "127.0.0.1"
        )
        try:
            max_side = int(upload.get("max_side", 2400))
        except (TypeError, ValueError):
            max_side = 2400
        max_side = min(max(max_side, 0), 6000)
        jpeg_quality = _quality(upload.get("jpeg_quality"), 0.85)
        return AppConfig(
            web=WebConfig(
                mode=_mode_from_web(web),
                port=max(1, port),
                auto_open=auto_open,
                theme=theme,
                trusted_proxies=trusted_proxies,
            ),
            prompts=PromptConfig(
                language=(
                    str(prompts.get("language") or "zh").strip().lower() or "zh"
                )
            ),
            extraction=ExtractionConfig(
                preferred_language=str(
                    extraction.get("preferred_language") or ""
                )
                .strip()
                .lower()
            ),
            auth=AuthConfig(
                session_ttl_hours=session_ttl,
                cookie_name=cookie_name or "ncs_session",
                login_pair_limit=_bounded_int(
                    auth.get("login_pair_limit"), 5, 1, 1000
                ),
                login_pair_window_seconds=_bounded_int(
                    auth.get("login_pair_window_seconds"), 300, 10, 604800
                ),
                login_pair_lock_seconds=_bounded_int(
                    auth.get("login_pair_lock_seconds"), 300, 10, 604800
                ),
                login_account_limit=_bounded_int(
                    auth.get("login_account_limit"), 20, 1, 1000
                ),
                login_account_window_seconds=_bounded_int(
                    auth.get("login_account_window_seconds"),
                    1800,
                    10,
                    604800,
                ),
                login_account_lock_seconds=_bounded_int(
                    auth.get("login_account_lock_seconds"), 900, 10, 604800
                ),
                login_ip_limit=_bounded_int(
                    auth.get("login_ip_limit"), 100, 1, 10000
                ),
                login_ip_window_seconds=_bounded_int(
                    auth.get("login_ip_window_seconds"), 600, 10, 604800
                ),
                login_ip_lock_seconds=_bounded_int(
                    auth.get("login_ip_lock_seconds"), 600, 10, 604800
                ),
            ),
            upload=UploadConfig(
                max_side=max_side,
                jpeg_quality=jpeg_quality,
            ),
        )
    return DEFAULT_APP_CONFIG


APP_CONFIG = load_app_config()

# ---------------------------------------------------------------- 路径
INPUT_DIR = BASE_DIR / "input"
OUTPUT_DIR = BASE_DIR / "output"
OCR_RAW_DIR = OUTPUT_DIR / "ocr_raw"
EXCEL_PATH = OUTPUT_DIR / "名片库.xlsx"
STATE_PATH = OUTPUT_DIR / ".state.json"
LLM_CACHE_PATH = OUTPUT_DIR / ".llm_cache.json"
REVIEW_CSV_PATH = OUTPUT_DIR / "needs_review.csv"
MODEL_DIR = BASE_DIR / "models"

# 卡片库：一个目录 = 一张名片，目录名 = 第一张图的 SHA256
DATA_DIR = BASE_DIR / "data"
CARDS_DIR = DATA_DIR / "cards"
TRASH_DIR = DATA_DIR / "trash"
TMP_DIR = DATA_DIR / "tmp"
ARCHIVE_DIR = OUTPUT_DIR / "archive"
INDEX_PATH = DATA_DIR / "index.json"
# 登录用户与 session；不进版本库，随 data/ 一起备份
AUTH_DB_PATH = DATA_DIR / "auth.db"

SUPPORTED_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}
IMAGE_FORMAT_EXT = {
    "JPEG": ".jpg",
    "PNG": ".png",
    "WEBP": ".webp",
    "BMP": ".bmp",
    "TIFF": ".tif",
    "MPO": ".jpg",
}
MAX_UPLOAD_MB = 20
MAX_IMAGES_PER_CARD = 2
THUMB_MAX_SIDE = 480


# ---------------------------------------------------------------- WebUI
WEB_MODE = APP_CONFIG.web.mode
WEB_HOST = APP_CONFIG.web.host
WEB_PORT = APP_CONFIG.web.port
WEB_AUTO_OPEN = APP_CONFIG.web.auto_open
UPLOAD_MAX_SIDE = APP_CONFIG.upload.max_side
UPLOAD_JPEG_QUALITY = APP_CONFIG.upload.jpeg_quality

# 卡片状态
CARD_STATUS_LABELS = {
    "collecting": "未识别",
    "ocr_pending": "未识别",
    "ocr_running": "识别文字中",
    "ocr_done": "未识别",
    "processing": "识别中",
    "done": "已完成",
    "stale": "未识别",
    "failed": "失败",
    "ocr_failed": "OCR 失败",
}

# ---------------------------------------------------------------- 字段
# 内部字段名 -> Excel 表头
FIELD_HEADERS: dict[str, str] = {
    "name": "姓名",
    "company": "公司",
    "department": "部门",
    "title": "职位",
    "mobile": "手机",
    "landline": "座机",
    "fax": "传真",
    "email": "邮箱",
    "website": "网址",
    "wechat": "微信",
    "qr_wx_type": "微信二维码类型",
    "qr_wx": "微信二维码",
    "address": "地址",
    "main_business": "公司主营业务",
}

FIELDS: list[str] = list(FIELD_HEADERS)

# 卡片级跟进字段：由数据视图手工维护，不参与 OCR / LLM 抽取
RELATIONSHIP_OPTIONS: dict[str, tuple[str, ...]] = {
    "wechat_contact": ("已加", "待通过", "已拒绝", "未加", "未标记"),
    "nature": (
        "已是客户",
        "已是供应商",
        "潜在客户",
        "潜在供应商",
        "无契机",
        "未标记",
    ),
}
RELATIONSHIP_FIELDS: tuple[str, ...] = tuple(RELATIONSHIP_OPTIONS)
RELATIONSHIP_DEFAULTS: dict[str, str] = dict.fromkeys(
    RELATIONSHIP_FIELDS, "未标记"
)
RELATIONSHIP_HEADERS: dict[str, str] = {
    "wechat_contact": "微信联系状态",
    "nature": "性质",
}

# 合作业务员是卡片级单值，保存登录名；空字符串表示未指派
COOPERATOR_FIELD = "cooperator"
COOPERATOR_HEADER = "合作业务员"
COOPERATOR_DEFAULT = ""

# 微信联系状态按用户独立记录；「未标记」表示该用户没有记录，不落盘
WECHAT_MARK_OPTIONS: tuple[str, ...] = ("已加", "待通过", "已拒绝", "未加")
WECHAT_MARK_UNSET = "未标记"
WECHAT_MARK_CHOICES: tuple[str, ...] = (
    *WECHAT_MARK_OPTIONS,
    WECHAT_MARK_UNSET,
)
NATURE_OPTIONS: tuple[str, ...] = RELATIONSHIP_OPTIONS["nature"]


def relationship_value(meta: dict, field: str) -> str:
    """Return a stored relationship value, falling back to its default.

    Args:
        meta: Card metadata that may or may not contain the field.
        field: Relationship field name.

    Returns:
        The stored value when it is still allowed, otherwise the default.
    """
    value = meta.get(field)
    if value in RELATIONSHIP_OPTIONS[field]:
        return str(value)
    return RELATIONSHIP_DEFAULTS[field]


# 由正则直接确定、可信度最高的字段（LLM 结果不得覆盖）
RULE_FIELDS = ("mobile", "landline", "fax", "email", "website", "wechat")
# 交由 LLM 抽取的语义字段
LLM_FIELDS = (
    "name",
    "company",
    "department",
    "title",
    "address",
    "main_business",
)
# 允许归纳、无法逐字 grounding 的字段（单独做宽松校验）
SUMMARY_FIELDS = ("main_business",)

# 导出表头：ID + 字段 + 图片 + 溯源信息
ID_HEADER = "ID"
ENTRY_HEADER = (
    "条目序号"  # 暂不导出：当前每卡只有 1 条，meta 里的 entry_index 保留备用
)
EXPORT_TAIL_HEADERS = [
    "图片数",
    "图片",
    "置信度",
    "需复核",
    "复核员",
    "上传者",
    "复核原因",
    "识别时间",
    "模型",
    "重复",
]
WECHAT_MARK_HEADERS: dict[str, str] = {
    status: f"{status}销售员" for status in WECHAT_MARK_OPTIONS
}
EXPORT_HEADERS: list[str] = (
    [ID_HEADER]
    + [FIELD_HEADERS[f] for f in FIELDS]
    + [RELATIONSHIP_HEADERS["nature"], COOPERATOR_HEADER]
    + [WECHAT_MARK_HEADERS[status] for status in WECHAT_MARK_OPTIONS]
    + EXPORT_TAIL_HEADERS
)
HEADERS: list[str] = EXPORT_HEADERS

OCR_SHEET = "OCR原文"
DATA_SHEET = "名片字段"

# ---------------------------------------------------------------- 二维码
QR_MAX_SIDE = 2400  # 二维码解码用高分辨率图的长边（太小解不出，太大占内存）
QR_TILE_TARGET = 1000  # 切块放大后的目标边长
QR_CROP_TARGETS = (600, 1000)  # 按检测框裁切后放大的目标边长

# ---------------------------------------------------------------- 预处理参数
IMAGE_MAX_SIDE = 1600  # 送进 OCR 的最长边，兼顾速度与精度
MIN_CARD_AREA_RATIO = 0.12  # 四边形面积占整图比例下限，过小认为检测失败
MAX_CARD_AREA_RATIO = 0.985  # 贴近满幅说明没框住背景，意义不大
MAX_CARD_ASPECT = 2.2  # 拉平后长边/短边上限，过高说明只框到卡片内部色块
# 矫正结果可疑时，再用未矫正原图识别一次，取文字更完整的结果
RECTIFY_SUSPECT_AREA_RATIO = 0.5  # 四边形占整图比例低于此值视为可疑
RECTIFY_SUSPECT_ASPECT = 1.9  # 拉平后长边/短边超过此值视为可疑
RECTIFY_SUSPECT_EDGE_RATIO = 0.5  # 贴住裁切边界的行框占比达到此值视为可疑
RECTIFY_EDGE_MARGIN = 0.015  # 行框距边界的容差，占对应边长的比例
RECTIFY_FALLBACK_GAIN = 1.05  # 原图质量需超出矫正结果的比例才替换
ENABLE_RECTIFY = True

# ---------------------------------------------------------------- OCR 参数
LOW_LINE_SCORE = 0.72  # 单行置信度低于此值参与“需复核”判断
LOW_MEAN_SCORE = 0.60  # 整图均值低于此值触发换角度/增强重试

# ---------------------------------------------------------------- 置信度与复核
CONFIDENCE_REVIEW_THRESHOLD = 0.72

# ---------------------------------------------------------------- LLM
PROMPT_VERSION = "v8"
# 提示词语言：对应 config/prompts/<lang>/，默认 zh
PROMPT_LANG = APP_CONFIG.prompts.language
# 字段语言偏好：中英文写法同时出现时优先输出的语言；空值跟随提示词语言
PREFERRED_LANGUAGE = APP_CONFIG.effective_language()


def ensure_config_files() -> None:
    """Create runtime YAML files from their tracked defaults."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    pairs = (
        (APP_CONFIG_PATH, APP_CONFIG_DEFAULT_PATH),
        (PROVIDERS_PATH, PROVIDERS_DEFAULT_PATH),
    )
    for runtime, default in pairs:
        if runtime.exists() or not default.exists():
            continue
        shutil.copyfile(default, runtime)


def ensure_dirs() -> None:
    """Create the runtime directories the application writes to."""
    for d in (
        INPUT_DIR,
        OUTPUT_DIR,
        OCR_RAW_DIR,
        DATA_DIR,
        CARDS_DIR,
        TRASH_DIR,
        TMP_DIR,
        ARCHIVE_DIR,
    ):
        d.mkdir(parents=True, exist_ok=True)
