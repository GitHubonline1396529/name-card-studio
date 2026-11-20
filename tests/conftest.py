"""Shared fixtures: temporary runtime dirs, image bytes and sample text."""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def make_image_bytes(
    size: tuple[int, int] = (640, 400),
    color: tuple[int, int, int] = (250, 250, 250),
) -> bytes:
    """Render a solid-colour PNG and return its bytes.

    Args:
        size: Image size in pixels.
        color: RGB fill colour.

    Returns:
        Encoded PNG bytes.
    """
    image = Image.new("RGB", size, color)
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def reset_web_runtime():
    """Reset the process-wide LAN broadcast state before every test."""
    from src.web.runtime import RUNTIME

    RUNTIME.reset()
    yield
    RUNTIME.reset()


@pytest.fixture
def image_bytes() -> bytes:
    """Return a light 640x400 PNG used as the front side."""
    return make_image_bytes()


@pytest.fixture
def second_image_bytes() -> bytes:
    """Return a differently sized PNG used as the back side."""
    return make_image_bytes(size=(620, 380), color=(240, 245, 250))


@pytest.fixture
def third_image_bytes() -> bytes:
    """Return a dark PNG used to test the image limit."""
    return make_image_bytes(size=(300, 200), color=(10, 20, 30))


@pytest.fixture
def isolated_config(tmp_path, monkeypatch):
    """Point every runtime directory at a temporary location."""
    from src import config

    monkeypatch.setenv("NAME_CARD_DISABLE_KEYRING", "1")
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "output"
    config_dir = tmp_path / "config"
    monkeypatch.setattr(config, "CONFIG_DIR", config_dir)
    monkeypatch.setattr(config, "APP_CONFIG_PATH", config_dir / "app.yaml")
    monkeypatch.setattr(
        config,
        "APP_CONFIG_DEFAULT_PATH",
        ROOT / "config" / "app.default.yaml",
    )
    monkeypatch.setattr(config, "PROVIDERS_PATH", config_dir / "providers.yaml")
    monkeypatch.setattr(
        config,
        "PROVIDERS_DEFAULT_PATH",
        ROOT / "config" / "providers.default.yaml",
    )
    monkeypatch.setattr(
        config,
        "PROVIDERS_EXAMPLE_PATH",
        ROOT / "config" / "providers.example.yaml",
    )
    secret_dir = tmp_path / "secrets"
    monkeypatch.setattr(config, "SECRET_DIR", secret_dir)
    monkeypatch.setattr(config, "MASTER_KEY_PATH", secret_dir / "master.key")
    monkeypatch.setattr(config, "MODEL_DIR", tmp_path / "models")
    monkeypatch.setattr(config, "DATA_DIR", data_dir)
    monkeypatch.setattr(config, "CARDS_DIR", data_dir / "cards")
    monkeypatch.setattr(config, "TRASH_DIR", data_dir / "trash")
    monkeypatch.setattr(config, "TMP_DIR", data_dir / "tmp")
    monkeypatch.setattr(config, "INDEX_PATH", data_dir / "index.json")
    monkeypatch.setattr(config, "AUTH_DB_PATH", data_dir / "auth.db")
    monkeypatch.setattr(config, "OUTPUT_DIR", output_dir)
    monkeypatch.setattr(config, "OCR_RAW_DIR", output_dir / "ocr_raw")
    monkeypatch.setattr(config, "ARCHIVE_DIR", output_dir / "archive")
    monkeypatch.setattr(config, "EXCEL_PATH", output_dir / "cards.xlsx")
    monkeypatch.setattr(
        config, "LLM_CACHE_PATH", output_dir / ".llm_cache.json"
    )
    monkeypatch.setattr(config, "INPUT_DIR", tmp_path / "input")
    # Saving settings rewrites these in-process globals; snapshot them so a
    # test that calls the settings API cannot leak values into later tests.
    for name in (
        "APP_CONFIG",
        "WEB_MODE",
        "WEB_HOST",
        "WEB_PORT",
        "WEB_AUTO_OPEN",
        "UPLOAD_MAX_SIDE",
        "UPLOAD_JPEG_QUALITY",
        "PROMPT_LANG",
        "PREFERRED_LANGUAGE",
    ):
        monkeypatch.setattr(config, name, getattr(config, name))
    config.ensure_dirs()
    return config


@pytest.fixture
def card_store(isolated_config):
    """Return a card store rooted in the temporary data directory."""
    from src.storage.card_store import CardStore

    return CardStore()


@pytest.fixture
def provider_store(isolated_config):
    """Return a provider store rooted in the temporary config directory."""
    from src.providers.secrets import SecretBox
    from src.providers.store import ProviderStore

    box = SecretBox(
        key_path=isolated_config.MASTER_KEY_PATH,
        use_keyring=False,
    )
    return ProviderStore(secret_box=box)


@pytest.fixture
def sample_text() -> str:
    """Return OCR text of one complete business card."""
    return "\n".join(
        [
            "上海斗鹰国际物流有限公司",
            "张伟",
            "销售经理",
            "手机：138 0013 8000",
            "电话：021-6677 5102",
            "传真：021-6677 5103",
            "邮箱：zhangwei@douying.com",
            "网址：www.douying.com",
            "微信：zhangwei_tech",
            "地址：上海市浦东新区世纪大道 100 号环球金融中心 18 楼",
        ]
    )
