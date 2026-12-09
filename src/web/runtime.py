"""Mutable state for the current WebUI process.

The bind address and port are decided when the server starts. LAN broadcast is
a separate gate: a wildcard bind makes broadcast available, but every restart
still begins with the gate closed and only `su` can open it from the WebUI.
This state must never be persisted.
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
        source: `config` or `cli`; used by the settings view.
        lan_available: Whether this run listens beyond loopback, so the WebUI
            can offer the broadcast switch.
        lan_enabled: Whether LAN clients are currently accepted.
        can_toggle: Whether `su` may open or close broadcast from the page.
    """

    host: str = "127.0.0.1"
    port: int = 8765
    mode: str = "local"
    source: str = "config"
    lan_available: bool = False
    lan_enabled: bool = False
    can_toggle: bool = False

    def configure(
        self,
        *,
        host: str,
        port: int,
        mode: str,
        source: str,
        lan_available: bool,
        lan_enabled: bool,
        can_toggle: bool,
    ) -> None:
        """Replace the state for a newly started server.

        Args:
            host: Address uvicorn bound to.
            port: Port uvicorn bound to.
            mode: Saved access mode.
            source: Origin of the bind decision.
            lan_available: Whether LAN clients could be accepted at all.
            lan_enabled: Whether LAN clients are accepted right now.
            can_toggle: Whether the UI may change LAN exposure this run.
        """
        self.host = host
        self.port = port
        self.mode = mode
        self.source = source
        self.lan_available = bool(lan_available)
        self.lan_enabled = bool(lan_enabled)
        self.can_toggle = bool(can_toggle)

    def reset(self) -> None:
        """Return to the safe defaults used by tests and plain imports."""
        self.configure(
            host="127.0.0.1",
            port=8765,
            mode="local",
            source="config",
            lan_available=False,
            lan_enabled=False,
            can_toggle=False,
        )

    def snapshot(self) -> RuntimeState:
        """Return an immutable copy for tests and rollback."""
        return replace(self)

    def accepts_client(self, client_host: str | None) -> bool:
        """Return whether a request from `client_host` may proceed.

        A process bound to loopback can only receive local requests, so the
        check is skipped there. A LAN-capable process rejects remote clients
        until broadcast is enabled, while always accepting loopback so `su`
        can turn the gate back on from the server itself.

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
            "available": self.lan_available,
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
