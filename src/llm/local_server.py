"""Supervise local `llama-server` processes independently of app startup."""

from __future__ import annotations

import atexit
import contextlib
import logging
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path

import requests

from .. import config, messages
from ..core.fs import display_path, redact_text
from ..providers.models import LLMConfig, LocalServerConfig
from ..providers.store import ProviderStore

log = logging.getLogger(__name__)

_CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


class ServerStartError(RuntimeError):
    """Raised when a local model server cannot be started or reached."""


class LocalServer:
    """Handle for a `llama-server` subprocess started by this process.

    Attributes:
        cfg: Command line settings the process was started with.
        started_at: Monotonic start timestamp.
    """

    def __init__(
        self,
        proc: subprocess.Popen,
        log_file,
        cfg: LocalServerConfig,
        log_path: Path,
    ):
        """Store the process, its log handle and the settings used.

        Args:
            proc: Running subprocess.
            log_file: Open handle receiving the server output.
            cfg: Settings used to build the command line.
            log_path: File receiving the server output.
        """
        self._proc = proc
        self._log_file = log_file
        self.cfg = cfg
        self._log_path = log_path
        self.started_at = time.monotonic()
        self._stopped = False

    @property
    def pid(self) -> int:
        """Return the process ID."""
        return self._proc.pid

    @property
    def alive(self) -> bool:
        """Return whether the subprocess is still running."""
        return self._proc.poll() is None

    @property
    def uptime(self) -> int:
        """Return the number of seconds since the process started."""
        return int(time.monotonic() - self.started_at)

    def log_path(self) -> Path:
        """Return the log path this process writes to."""
        return self._log_path

    def log_tail(self, limit: int = 2000) -> str:
        """Return the last characters of the server log.

        Args:
            limit: Number of trailing characters to keep.

        Returns:
            The log tail, or an empty string when the log cannot be read.
        """
        try:
            text = self.log_path().read_text(encoding="utf-8", errors="replace")
        except Exception:
            return ""
        return text[-limit:].strip()

    def stop(self) -> None:
        """Terminate the subprocess and close its log file.

        The call is idempotent: repeated stops and an already dead process
        are ignored.
        """
        if self._stopped:
            return
        self._stopped = True
        if self.alive:
            log.debug("Stopping local model server (pid=%s)", self._proc.pid)
            self._proc.terminate()
            try:
                self._proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self._proc.kill()
                with contextlib.suppress(subprocess.TimeoutExpired):
                    self._proc.wait(timeout=5)
        with contextlib.suppress(Exception):
            self._log_file.close()


def _health_url(cfg: LLMConfig) -> str:
    from urllib.parse import urlparse

    parsed = urlparse(cfg.base_url)
    scheme = parsed.scheme or "http"
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 18080
    return f"{scheme}://{host}:{port}/health"


def is_healthy(cfg: LLMConfig, timeout: float = 1.5) -> bool:
    """Return whether the llama-server `/health` endpoint reports OK.

    Only the documented `{"status":"ok"}` payload counts, so an unrelated
    web service on the same port cannot be mistaken for the local model.
    """
    try:
        resp = requests.get(_health_url(cfg), timeout=timeout)
        if resp.status_code != 200:
            return False
        text = resp.text.strip().lower()
        return '"status"' in text and '"ok"' in text
    except Exception:
        return False


def _port_open(cfg: LLMConfig) -> bool:
    import socket
    from urllib.parse import urlparse

    parsed = urlparse(cfg.base_url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 18080
    try:
        with socket.create_connection((host, port), timeout=1.0):
            return True
    except OSError:
        return False


def _resolve_exe(exe: str) -> str | None:
    path = Path(exe).expanduser()
    if path.exists():
        return str(path)
    return shutil.which(exe)


def _cmd(cfg: LocalServerConfig) -> list[str]:
    exe = _resolve_exe(cfg.exe)
    if not exe:
        raise ServerStartError(
            messages.LOCAL_SERVER_EXE_MISSING.format(exe=display_path(cfg.exe))
        )
    if not cfg.model_path:
        raise ServerStartError(messages.LOCAL_SERVER_MODEL_MISSING)
    model = cfg.resolved_model_path(config.BASE_DIR)
    if not model.is_file():
        raise ServerStartError(
            messages.LOCAL_SERVER_MODEL_NOT_FOUND.format(
                path=display_path(model)
            )
        )
    args = [
        exe,
        "-m",
        str(model),
        "--host",
        cfg.host,
        "--port",
        str(cfg.port),
        "-c",
        str(cfg.ctx),
        "-t",
        str(cfg.threads),
        "-ngl",
        str(cfg.ngl),
        "--parallel",
        "1",
        "--jinja",
    ]
    args.extend(cfg.extra_args)
    return args


def list_local_models() -> list[dict]:
    """Return GGUF files found under `models/`.

    Returns:
        Sorted records with name, path and size.
    """
    root = config.MODEL_DIR
    if not root.exists():
        return []
    items = []
    for path in root.rglob("*.gguf"):
        if not path.is_file():
            continue
        try:
            size = path.stat().st_size
        except OSError:
            size = 0
        items.append(
            {
                "name": path.name,
                "relative": display_path(path),
                "size": size,
            }
        )
    return sorted(items, key=lambda item: item["relative"].lower())


def local_catalog() -> dict:
    """Return local llama.cpp discovery information for the WebUI."""
    exe = _resolve_exe("llama-server")
    return {
        "llama_server": {
            "found": bool(exe),
            "name": Path(exe).name if exe else "",
        },
        "model_dir": "models",
        "models": list_local_models(),
    }


def list_served_models(cfg: LLMConfig, timeout: float = 3.0) -> list[str]:
    """Return model IDs exposed by a running local server.

    Args:
        cfg: Local provider settings.
        timeout: Request timeout in seconds.

    Returns:
        Model IDs, or an empty list when the server is unreachable.
    """
    try:
        response = requests.get(cfg.models_url, timeout=timeout)
        if response.status_code != 200:
            return []
        data = response.json()
    except Exception:
        return []
    items = data.get("data") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    return [str(item.get("id")) for item in items if item.get("id")]


def _public_status(data: dict) -> dict:
    """Strip deployment paths from a local server status payload.

    Args:
        data: Raw status payload built by the manager.

    Returns:
        A copy with `log_path` removed and remaining paths shortened.
    """
    result = dict(data)
    result.pop("log_path", None)
    if result.get("model_path"):
        result["model_path"] = display_path(result["model_path"])
    if result.get("error"):
        result["error"] = redact_text(result["error"])
    return result


class LocalServerManager:
    """Start, stop and inspect local provider processes.

    Attributes:
        store: Provider store used to resolve runtime settings.
    """

    def __init__(self, store: ProviderStore | None = None):
        """Create a manager around one provider store.

        Args:
            store: Provider store; a default store is created when omitted.
        """
        self.store = store or ProviderStore()
        self._servers: dict[str, LocalServer] = {}
        self._states: dict[str, dict] = {}
        self._threads: dict[str, threading.Thread] = {}
        self._locks: dict[str, threading.Lock] = {}
        self._lock = threading.Lock()
        atexit.register(self.stop_all)

    def _provider_lock(self, provider_id: str) -> threading.Lock:
        with self._lock:
            if provider_id not in self._locks:
                self._locks[provider_id] = threading.Lock()
            return self._locks[provider_id]

    def _cfg(self, provider_id: str) -> LLMConfig:
        record = self.store.get(provider_id)
        return record.to_llm_config(self.store.secret_box)

    def _record(self, provider_id: str):
        return self.store.get(provider_id)

    def _log_path(self, provider_id: str) -> Path:
        return config.OUTPUT_DIR / f"llama_server_{provider_id}.log"

    def _status_payload(self, provider_id: str) -> dict:
        """Return the raw state of one local provider.

        Args:
            provider_id: Provider ID.

        Returns:
            A status payload with state, PID, port, model and log path.
        """
        record = self._record(provider_id)
        if not record.is_local:
            raise ServerStartError(messages.LOCAL_SERVER_NOT_LOCAL)
        cfg = record.to_llm_config(self.store.secret_box)
        server = self._servers.get(provider_id)
        state = self._states.get(provider_id, {})
        if state.get("state") == "starting":
            return {**state, "provider_id": provider_id}
        if server and server.alive:
            return {
                "provider_id": provider_id,
                "state": "running",
                "pid": server.pid,
                "port": record.port,
                "model_path": record.model_path,
                "uptime": server.uptime,
                "external": False,
                "log_path": str(self._log_path(provider_id)),
                "error": "",
            }
        if is_healthy(cfg):
            return {
                "provider_id": provider_id,
                "state": "external",
                "pid": 0,
                "port": record.port,
                "model_path": record.model_path,
                "uptime": 0,
                "external": True,
                "log_path": str(self._log_path(provider_id)),
                "error": "",
            }
        model_file = (
            cfg.local.resolved_model_path(config.BASE_DIR)
            if cfg.local
            else None
        )
        if not record.model_path:
            local_state = "not_configured"
            detail = messages.LOCAL_SERVER_MODEL_MISSING
        elif model_file is not None and not model_file.is_file():
            local_state = "not_configured"
            detail = messages.LOCAL_SERVER_MODEL_NOT_FOUND.format(
                path=display_path(model_file)
            )
        elif not _resolve_exe(record.exe):
            local_state = "not_installed"
            detail = messages.LOCAL_SERVER_EXE_MISSING.format(
                exe=display_path(record.exe)
            )
        elif state.get("state") == "failed":
            local_state = "failed"
            detail = state.get("error", "")
        else:
            local_state = "stopped"
            detail = state.get("error", "")
        return {
            "provider_id": provider_id,
            "state": local_state,
            "pid": 0,
            "port": record.port,
            "model_path": record.model_path,
            "uptime": 0,
            "external": False,
            "log_path": str(self._log_path(provider_id)),
            "error": detail,
        }

    def status(self, provider_id: str) -> dict:
        """Return a display-safe state payload for one local provider.

        Args:
            provider_id: Provider ID.

        Returns:
            State, PID, port, model name and message. Absolute paths and the
            log location are removed so a remote WebUI can show the result.
        """
        return _public_status(self._status_payload(provider_id))

    def _spawn(self, provider_id: str, cfg: LLMConfig) -> LocalServer:
        if not cfg.local:
            raise ServerStartError(messages.LOCAL_SERVER_NOT_LOCAL)
        if is_healthy(cfg):
            raise ServerStartError(messages.LOCAL_SERVER_ALREADY_RUNNING)
        if _port_open(cfg):
            raise ServerStartError(
                messages.LOCAL_SERVER_PORT_BUSY.format(port=cfg.local.port)
            )
        cmd = _cmd(cfg.local)
        config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        log_path = self._log_path(provider_id)
        log_file = open(log_path, "a", encoding="utf-8")  # noqa: SIM115
        log_file.write(
            f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')}"
            f" start {provider_id} =====\n"
        )
        log_file.write(" ".join(cmd) + "\n")
        log_file.flush()
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                creationflags=_CREATE_NO_WINDOW,
            )
        except OSError as exc:
            log_file.close()
            raise ServerStartError(
                messages.LOCAL_SERVER_START_FAILED.format(error=exc)
            ) from exc
        server = LocalServer(proc, log_file, cfg.local, log_path)
        self._servers[provider_id] = server
        self._states[provider_id] = {
            "state": "starting",
            "pid": proc.pid,
            "port": cfg.local.port,
            "model_path": cfg.local.model_path,
            "uptime": 0,
            "external": False,
            "log_path": str(log_path),
            "error": "",
        }
        return server

    def _wait_ready(self, provider_id: str, cfg: LLMConfig) -> None:
        server = self._servers.get(provider_id)
        if not server or not cfg.local:
            return
        deadline = time.monotonic() + cfg.local.start_timeout
        while time.monotonic() < deadline:
            if is_healthy(cfg, timeout=1.0):
                self._states[provider_id] = {
                    **self._states.get(provider_id, {}),
                    "state": "running",
                    "error": "",
                }
                return
            if not server.alive:
                tail = server.log_tail()
                server.stop()
                self._servers.pop(provider_id, None)
                self._states[provider_id] = {
                    **self._states.get(provider_id, {}),
                    "state": "failed",
                    "error": messages.LOCAL_SERVER_EXITED.format(
                        path=self._log_path(provider_id),
                        tail=tail,
                    ),
                }
                return
            time.sleep(1.0)
        tail = server.log_tail()
        server.stop()
        self._servers.pop(provider_id, None)
        self._states[provider_id] = {
            **self._states.get(provider_id, {}),
            "state": "failed",
            "error": messages.LOCAL_SERVER_TIMEOUT.format(
                seconds=cfg.local.start_timeout,
                path=self._log_path(provider_id),
                tail=tail,
            ),
        }

    def start(self, provider_id: str, *, wait: bool = False) -> dict:
        """Start a local provider.

        Args:
            provider_id: Provider ID.
            wait: Block until the health check passes or fails.

        Returns:
            The current status payload.
        """
        lock = self._provider_lock(provider_id)
        with lock:
            cfg = self._cfg(provider_id)
            if is_healthy(cfg):
                self._states[provider_id] = {
                    "state": "external",
                    "pid": 0,
                    "port": cfg.local.port if cfg.local else 0,
                    "model_path": cfg.local.model_path if cfg.local else "",
                    "uptime": 0,
                    "external": True,
                    "log_path": str(self._log_path(provider_id)),
                    "error": "",
                }
                return self.status(provider_id)
            server = self._servers.get(provider_id)
            if server and server.alive:
                return self.status(provider_id)
            self._spawn(provider_id, cfg)
        if wait:
            self._wait_ready(provider_id, cfg)
            return self.status(provider_id)
        thread = threading.Thread(
            target=self._wait_ready,
            args=(provider_id, cfg),
            name=f"llama-{provider_id}",
            daemon=True,
        )
        self._threads[provider_id] = thread
        thread.start()
        return self.status(provider_id)

    def ensure_running(
        self, provider_id: str, *, allow_autostart: bool = True
    ) -> dict:
        """Ensure a local provider is reachable, starting it when allowed.

        Args:
            provider_id: Provider ID.
            allow_autostart: Whether batch jobs may start the server.

        Returns:
            The current status payload.
        """
        record = self._record(provider_id)
        cfg = record.to_llm_config(self.store.secret_box)
        if is_healthy(cfg):
            return self.status(provider_id)
        if not allow_autostart or not record.autostart:
            raise ServerStartError(messages.LOCAL_SERVER_AUTOSTART_OFF)
        return self.start(provider_id, wait=True)

    def start_on_boot(self) -> None:
        """Start enabled local providers marked ``start_on_boot``.

        Each provider is started independently so one broken executable or
        model path cannot block the others or HTTP startup. ``start`` checks
        health first and serializes on the provider lock, so an existing
        external service is reused and concurrent batch starts stay
        idempotent.
        """
        try:
            records = self.store.load()
        except Exception as exc:
            log.warning("Could not load providers for boot start: %s", exc)
            return
        for record in records:
            if not record.enabled or not record.is_local:
                continue
            if not record.start_on_boot:
                continue
            try:
                status = self.start(record.id, wait=False)
                log.info(
                    "Boot start for local provider %s: %s",
                    record.id,
                    status.get("state", "unknown"),
                )
            except Exception as exc:
                log.warning(
                    "Failed to start local provider %s at boot: %s",
                    record.id,
                    exc,
                )

    def stop(self, provider_id: str) -> dict:
        """Stop a local provider started by this process.

        Args:
            provider_id: Provider ID.

        Returns:
            The current status payload.
        """
        lock = self._provider_lock(provider_id)
        with lock:
            server = self._servers.get(provider_id)
            if server is None:
                cfg = self._cfg(provider_id)
                if is_healthy(cfg):
                    raise ServerStartError(messages.LOCAL_SERVER_EXTERNAL_STOP)
                return self.status(provider_id)
            server.stop()
            self._servers.pop(provider_id, None)
            self._states[provider_id] = {
                **self._states.get(provider_id, {}),
                "state": "stopped",
                "pid": 0,
                "uptime": 0,
                "error": "",
            }
        return self.status(provider_id)

    def restart(self, provider_id: str, *, wait: bool = False) -> dict:
        """Stop and start a local provider.

        Args:
            provider_id: Provider ID.
            wait: Block until the health check passes or fails.

        Returns:
            The current status payload.
        """
        self.stop(provider_id)
        return self.start(provider_id, wait=wait)

    def logs(self, provider_id: str, tail: int = 4000) -> str:
        """Return the tail of a provider log without local paths."""
        path = self._log_path(provider_id)
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""
        return redact_text(text[-tail:])

    def resolve_model(self, cfg: LLMConfig) -> LLMConfig:
        """Fill in a local model name when the entry leaves it empty."""
        if not cfg.is_local or cfg.model:
            return cfg
        served = list_served_models(cfg)
        if served:
            return replace(cfg, model=served[0])
        path = (
            cfg.local.resolved_model_path(config.BASE_DIR)
            if cfg.local
            else None
        )
        return replace(cfg, model=path.stem if path else "local-model")

    def stop_all(self) -> None:
        """Stop every process started by this manager when configured."""
        for provider_id, server in list(self._servers.items()):
            try:
                record = self._record(provider_id)
                if record.stop_on_exit:
                    server.stop()
            except Exception:
                with contextlib.suppress(Exception):
                    server.stop()
            self._servers.pop(provider_id, None)
