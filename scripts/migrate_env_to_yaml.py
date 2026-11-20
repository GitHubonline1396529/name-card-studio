"""One-shot migration from the legacy `.env` file to `config/*.yaml`.

Run this once, then delete the script if you do not need it any more. It
parses the old file with the standard library, so `python-dotenv` is not
required.

Usage:
    python scripts/migrate_env_to_yaml.py --dry-run
    python scripts/migrate_env_to_yaml.py
    python scripts/migrate_env_to_yaml.py --plaintext --keep-env
"""

from __future__ import annotations

import argparse
import io
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ruamel.yaml import YAML

from src import config
from src.providers.models import ProviderRecord, fingerprint_key
from src.providers.secrets import SecretBox, key_hint

KNOWN_KEYS = {
    "WEB_HOST",
    "WEB_PORT",
    "WEB_AUTO_OPEN",
    "PROMPT_LANG",
    "LLM_BACKEND",
    "SILICONFLOW_API_KEY",
    "SF_API_KEY",
    "SF_BASE_URL",
    "SF_MODEL",
    "SF_CONCURRENCY",
    "SF_TIMEOUT",
    "SF_MAX_RETRIES",
    "SF_MIN_INTERVAL",
    "SF_JSON_SCHEMA",
    "SF_DISABLE_THINKING",
    "SF_MAX_TOKENS",
    "ZHIPUAI_API_KEY",
    "API_KEY",
    "GLM_BASE_URL",
    "GLM_MODEL",
    "GLM_CONCURRENCY",
    "GLM_TIMEOUT",
    "GLM_MAX_RETRIES",
    "GLM_MIN_INTERVAL",
    "GLM_JSON_SCHEMA",
    "GLM_MAX_TOKENS",
    "LOCAL_API_KEY",
    "LOCAL_BASE_URL",
    "LOCAL_MODEL",
    "LOCAL_MODEL_PATH",
    "LOCAL_TIMEOUT",
    "LOCAL_MAX_RETRIES",
    "LOCAL_MIN_INTERVAL",
    "LOCAL_JSON_SCHEMA",
    "LOCAL_MAX_TOKENS",
    "LLAMA_SERVER_EXE",
    "LLAMA_MODEL_PATH",
    "LLAMA_HOST",
    "LLAMA_PORT",
    "LLAMA_CTX",
    "LLAMA_THREADS",
    "LLAMA_NGL",
    "LLAMA_AUTOSTART",
    "LLAMA_START_TIMEOUT",
    "LLAMA_EXTRA_ARGS",
}


def parse_env(path: Path) -> dict[str, str]:
    """Parse a simple KEY=VALUE file.

    Args:
        path: `.env` path.

    Returns:
        Mapping of keys to values; comments and blank lines are ignored.
    """
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        key, separator, value = line.partition("=")
        if not separator:
            continue
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        values[key] = value
    return values


def _bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on", "y"}


def _int(value: str | None, default: int, minimum: int = 0) -> int:
    try:
        return max(minimum, int(str(value)))
    except (TypeError, ValueError):
        return default


def _float(value: str | None, default: float, minimum: float = 0) -> float:
    try:
        return max(minimum, float(str(value)))
    except (TypeError, ValueError):
        return default


def _port_from_url(url: str, default: int) -> int:
    from urllib.parse import urlparse

    try:
        return urlparse(url).port or default
    except Exception:
        return default


def build_app(values: dict[str, str]) -> dict:
    """Build the `config/app.yaml` payload from legacy values."""
    defaults = config.DEFAULT_APP_CONFIG
    # LAN exposure is now a per-run `serve --lan` decision. Never migrate an
    # old `WEB_HOST=0.0.0.0` into a persisted broadcast setting.
    mode = "local"
    port = _int(values.get("WEB_PORT"), defaults.web.port, 1)
    auto_open = _bool(values.get("WEB_AUTO_OPEN"), defaults.web.auto_open)
    language = (
        values.get("PROMPT_LANG", defaults.prompts.language).strip().lower()
        or defaults.prompts.language
    )
    return {
        "web": {"mode": mode, "port": port, "auto_open": auto_open},
        "prompts": {"language": language},
    }


def build_providers(values: dict[str, str]) -> list[ProviderRecord]:
    """Build provider records from legacy values."""
    records: list[ProviderRecord] = []
    sf_key = values.get("SILICONFLOW_API_KEY") or values.get("SF_API_KEY") or ""
    sf_base = values.get("SF_BASE_URL") or "https://api.siliconflow.cn/v1"
    sf_model = values.get("SF_MODEL") or "XingChenAGI/Xing4.0-29B"
    if sf_key or "SF_BASE_URL" in values or "SF_MODEL" in values:
        sf_extra = {}
        if _bool(values.get("SF_DISABLE_THINKING"), True):
            sf_extra["enable_thinking"] = False
        records.append(
            ProviderRecord.from_mapping(
                {
                    "id": "siliconflow",
                    "name": "硅基流动",
                    "type": "openai",
                    "enabled": bool(sf_key),
                    "base_url": sf_base,
                    "api_key": sf_key,
                    "key_hint": key_hint(sf_key),
                    "model": sf_model,
                    "concurrency": _int(values.get("SF_CONCURRENCY"), 3, 1),
                    "timeout": _float(values.get("SF_TIMEOUT"), 90.0, 5.0),
                    "max_retries": _int(values.get("SF_MAX_RETRIES"), 2, 0),
                    "min_interval": _float(
                        values.get("SF_MIN_INTERVAL"), 0.2, 0.0
                    ),
                    "max_tokens": _int(values.get("SF_MAX_TOKENS"), 400, 50),
                    "json_schema": _bool(values.get("SF_JSON_SCHEMA"), True),
                    "extra_body": sf_extra,
                }
            )
        )

    glm_key = values.get("ZHIPUAI_API_KEY") or values.get("API_KEY") or ""
    glm_base = (
        values.get("GLM_BASE_URL") or "https://open.bigmodel.cn/api/paas/v4"
    )
    glm_model = values.get("GLM_MODEL") or "glm-4.7-flash"
    if glm_key or "GLM_BASE_URL" in values or "GLM_MODEL" in values:
        records.append(
            ProviderRecord.from_mapping(
                {
                    "id": "glm",
                    "name": "智谱",
                    "type": "openai",
                    "enabled": bool(glm_key),
                    "base_url": glm_base,
                    "api_key": glm_key,
                    "key_hint": key_hint(glm_key),
                    "model": glm_model,
                    "concurrency": _int(values.get("GLM_CONCURRENCY"), 2, 1),
                    "timeout": _float(values.get("GLM_TIMEOUT"), 60.0, 5.0),
                    "max_retries": _int(values.get("GLM_MAX_RETRIES"), 2, 0),
                    "min_interval": _float(
                        values.get("GLM_MIN_INTERVAL"), 1.0, 0.0
                    ),
                    "max_tokens": _int(values.get("GLM_MAX_TOKENS"), 800, 50),
                    "json_schema": False,
                    "extra_body": {"thinking": {"type": "disabled"}},
                }
            )
        )

    local_base = values.get("LOCAL_BASE_URL") or "http://127.0.0.1:18080/v1"
    local_model_path = (
        values.get("LOCAL_MODEL_PATH") or values.get("LLAMA_MODEL_PATH") or ""
    )
    local_model = values.get("LOCAL_MODEL") or ""
    if not local_model and local_model_path:
        local_model = Path(local_model_path).stem
    extra_args = [
        part for part in (values.get("LLAMA_EXTRA_ARGS") or "").split() if part
    ]
    records.append(
        ProviderRecord.from_mapping(
            {
                "id": "local",
                "name": "本地 llama.cpp",
                "type": "llama_cpp",
                "enabled": bool(local_model_path),
                "exe": (values.get("LLAMA_SERVER_EXE") or "llama-server"),
                "model_path": local_model_path,
                "host": (values.get("LLAMA_HOST") or "127.0.0.1"),
                "port": _int(
                    values.get("LLAMA_PORT"),
                    _port_from_url(local_base, 18080),
                    1,
                ),
                "ctx": _int(values.get("LLAMA_CTX"), 4096, 512),
                "threads": _int(values.get("LLAMA_THREADS"), 8, 1),
                "ngl": _int(values.get("LLAMA_NGL"), 99, 0),
                "autostart": _bool(values.get("LLAMA_AUTOSTART"), True),
                "stop_on_exit": True,
                "start_timeout": _float(
                    values.get("LLAMA_START_TIMEOUT"), 180.0, 10.0
                ),
                "extra_args": extra_args,
                "model": local_model,
                "concurrency": 1,
                "timeout": _float(values.get("LOCAL_TIMEOUT"), 300.0, 5.0),
                "max_retries": _int(values.get("LOCAL_MAX_RETRIES"), 1, 0),
                "min_interval": _float(
                    values.get("LOCAL_MIN_INTERVAL"), 0.0, 0.0
                ),
                "max_tokens": _int(values.get("LOCAL_MAX_TOKENS"), 300, 50),
                "json_schema": _bool(values.get("LOCAL_JSON_SCHEMA"), True),
            }
        )
    )

    backend = (values.get("LLM_BACKEND") or "").strip().lower()
    aliases = {
        "sf": "siliconflow",
        "siliconflow": "siliconflow",
        "glm": "glm",
        "zhipu": "glm",
        "local": "local",
        "llamacpp": "local",
    }
    target = aliases.get(backend, "")
    if target:
        records.sort(key=lambda record: record.id != target)
    return records


def _yaml() -> YAML:
    yaml = YAML(typ="rt")
    yaml.version = (1, 2)
    yaml.preserve_quotes = True
    yaml.width = 1000
    yaml.indent(mapping=2, sequence=4, offset=2)
    return yaml


def dump_app(app: dict, default_path: Path) -> str:
    """Render `app.yaml`, reusing the tracked default comments when possible."""
    if default_path.exists():
        with default_path.open("r", encoding="utf-8") as handle:
            doc = _yaml().load(handle) or {}
    else:
        doc = {}
    doc["web"] = app["web"]
    doc["prompts"] = app["prompts"]
    stream = io.StringIO()
    _yaml().dump(doc, stream)
    return stream.getvalue()


def dump_providers(records: list[ProviderRecord], default_path: Path) -> str:
    """Render `providers.yaml`, reusing the tracked default header."""
    if default_path.exists():
        with default_path.open("r", encoding="utf-8") as handle:
            doc = _yaml().load(handle) or {}
    else:
        doc = {}
    doc["version"] = 1
    doc["providers"] = [record.to_mapping() for record in records]
    stream = io.StringIO()
    _yaml().dump(doc, stream)
    return stream.getvalue()


def encrypt_records(records: list[ProviderRecord], plaintext: bool) -> str:
    """Encrypt cloud API keys in place and return the scheme description."""
    for record in records:
        if record.api_key:
            record.key_fingerprint = fingerprint_key(record.api_key)
    if plaintext:
        return "plaintext (requested)"
    box = SecretBox()
    if not box.available:
        print("提示：当前环境无法加密，API Key 将以明文写入。")
        return "plaintext (encryption unavailable)"
    for record in records:
        if not record.api_key:
            continue
        token = box.encrypt(record.api_key)
        record.api_key_enc = token
        record.key_hint = key_hint(record.api_key)
        record.api_key = ""
    return box.scheme


def write_text(path: Path, text: str) -> None:
    """Write YAML atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def backup(path: Path) -> Path:
    """Copy an existing file next to itself with a timestamp."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = path.with_name(f"{path.name}.bak-{stamp}")
    shutil.copy2(path, target)
    return target


def main() -> int:
    """Run the migration."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--keep-env", action="store_true")
    parser.add_argument(
        "--plaintext",
        action="store_true",
        help="不加密 API Key，直接写入明文",
    )
    args = parser.parse_args()

    env_path = config.BASE_DIR / ".env"
    if not env_path.exists():
        print(f"未找到 {env_path}，无需迁移。")
        return 2
    values = parse_env(env_path)
    app_text = dump_app(build_app(values), config.APP_CONFIG_DEFAULT_PATH)
    records = build_providers(values)
    scheme = encrypt_records(records, args.plaintext)
    providers_text = dump_providers(records, config.PROVIDERS_DEFAULT_PATH)

    if args.dry_run:
        print("## config/app.yaml")
        print(app_text)
        print("## config/providers.yaml")
        print(providers_text)
        print(f"# encryption: {scheme}")
        return 0

    targets = [config.APP_CONFIG_PATH, config.PROVIDERS_PATH]
    existing = [path for path in targets if path.exists()]
    if existing and not args.force:
        print("以下配置文件已存在，未修改：")
        for path in existing:
            print(f"  - {path}")
        print("加 --force 覆盖，覆盖前会自动备份。")
        return 1
    for path in existing:
        print(f"备份 {path} -> {backup(path)}")
    write_text(config.APP_CONFIG_PATH, app_text)
    write_text(config.PROVIDERS_PATH, providers_text)

    print("已写入：")
    print(f"  - {config.APP_CONFIG_PATH}")
    print(f"  - {config.PROVIDERS_PATH}")
    print(f"加密方式：{scheme}")
    print("Provider：")
    for index, record in enumerate(records, start=1):
        mode = record.key_mode
        print(
            f"  {index}. {record.id:<12} {record.name:<10} "
            f"{record.type:<10} {mode}"
        )

    unmapped = sorted(set(values) - KNOWN_KEYS)
    if unmapped:
        print("未识别的旧键（已保留在 .env 备份中）：")
        print("  " + ", ".join(unmapped))

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    env_backup = env_path.with_name(f".env.migrated-{stamp}")
    shutil.copy2(env_path, env_backup)
    print(f"已备份旧配置：{env_backup}")
    if args.keep_env:
        print("按 --keep-env 保留了 .env。")
    else:
        env_path.unlink()
        print("已删除 .env。确认无误后可删除上面的备份。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
