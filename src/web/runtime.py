"""Mutable state for the current WebUI process.

The bind address, port and LAN broadcast switch are decided when the server
starts. Unlike `config.APP_CONFIG`, this state must never be persisted: a
restart always begins with LAN broadcast disabled unless `serve --lan` (or an
explicit `--host`) was passed.
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass, replace


def is_loopback_host(host: str | None) -> bool:
    """Return whether a client or bind address is loopback.

    Args:
        host: IPv4, IPv6 or hostname from a socket.

    Returns:
        `True` for `127.0.0.0/8`, `::1` and `localhost`.
    """
    if not host:
        return False
    text = host.strip().lower()
    if text == "localhost":
        return True
    if text.startswith("::ffff:"):
        text = text[7:]
    try:
        return ipaddress.ip_address(text).is_loopback
    except ValueError:
        return False


@dataclass
class RuntimeState:
    """Describe how the current process is listening.

    Attributes:
        host: Host passed to uvicorn.
        port: Port passed to uvicorn.
        mode: Saved access mode that produced the startup settings.
        source: `config`, `cli` or `lan`; used by the settings view.
        lan_started: Whether this run began with LAN exposure enabled.
        lan_enabled: Whether LAN clients are currently accepted.
        can_toggle: Whether `su` may pause or resume LAN broadcast.
    """

    host: str = "127.0.0.1"
    port: int = 8765
    mode: str = "local"
    source: str = "config"
    lan_started: bool = False
    lan_enabled: bool = False
    can_toggle: bool = False

    def configure(
        self,
        *,
        host: str,
        port: int,
        mode: str,
        source: str,
        lan_started: bool,
        can_toggle: bool,
    ) -> None:
        """Replace the state for a newly started server.

        Args:
            host: Address uvicorn bound to.
            port: Port uvicorn bound to.
            mode: Saved access mode.
            source: Origin of the bind decision.
            lan_started: Whether LAN exposure was requested at startup.
            can_toggle: Whether the UI may change LAN exposure this run.
        """
        self.host = host
        self.port = port
        self.mode = mode
        self.source = source
        self.lan_started = bool(lan_started)
        self.lan_enabled = bool(lan_started)
        self.can_toggle = bool(can_toggle)

    def reset(self) -> None:
        """Return to the safe defaults used by tests and plain imports."""
        self.configure(
            host="127.0.0.1",
            port=8765,
            mode="local",
            source="config",
            lan_started=False,
            can_toggle=False,
        )

    def snapshot(self) -> RuntimeState:
        """Return an immutable copy for tests and rollback."""
        return replace(self)

    def accepts_client(self, client_host: str | None) -> bool:
        """Return whether a request from `client_host` may proceed.

        A process bound to loopback can only receive local requests, so the
        check is skipped there. A LAN-bound process always accepts loopback
        clients, letting `su` turn broadcast back on from the server itself.

        Args:
            client_host: Peer address from the ASGI scope.

        Returns:
            `True` when the request should reach the application.
        """
        if is_loopback_host(self.host):
            return True
        return self.lan_enabled or is_loopback_host(client_host)

    def broadcast_payload(self) -> dict:
        """Return the LAN broadcast status shown by the settings page."""
        return {
            "started": self.lan_started,
            "enabled": self.lan_enabled,
            "can_toggle": self.can_toggle,
            "host": self.host,
            "port": self.port,
        }

    def runtime_payload(self) -> dict:
        """Return the actual bind state for the settings page."""
        return {
            "host": self.host,
            "port": self.port,
            "mode": self.mode,
            "source": self.source,
        }


RUNTIME = RuntimeState()
RUNTIME.reset()
