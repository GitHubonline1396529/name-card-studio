"""Detect LAN addresses for the WebUI share panel.

Only standard-library sockets are used; the module never sends traffic. The
default-route address is tried first because hostname resolution can return
stale adapters or VPN addresses.
"""

from __future__ import annotations

import ipaddress
import socket


def _default_route_ipv4() -> str:
    """Return the IPv4 address of the default route, or an empty string."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # Connecting a UDP socket does not send any packet; it only asks the
        # routing table which local address would be used.
        sock.connect(("8.8.8.8", 80))
        return str(sock.getsockname()[0])
    except OSError:
        return ""
    finally:
        sock.close()


def _private_ipv4(value: str) -> str | None:
    """Return a normalised private IPv4 address or `None`."""
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return None
    if address.version != 4 or not address.is_private:
        return None
    if address.is_loopback or address.is_link_local:
        return None
    return str(address)


def local_ipv4_addresses() -> list[str]:
    """Return reachable private IPv4 addresses, newest route first.

    Returns:
        Unique addresses, default-route address first. An empty list means
        no LAN address could be detected.
    """
    found: list[str] = []
    primary = _private_ipv4(_default_route_ipv4())
    if primary:
        found.append(primary)
    try:
        hostname = socket.gethostname()
        candidates = socket.gethostbyname_ex(hostname)[2]
    except OSError:
        candidates = []
    for candidate in candidates:
        address = _private_ipv4(candidate)
        if address and address not in found:
            found.append(address)
    return found


def share_urls(port: int) -> list[str]:
    """Build the login URLs the share panel should offer.

    Args:
        port: Port the WebUI listens on.

    Returns:
        One URL per detected private IPv4 address.
    """
    return [f"http://{host}:{port}/" for host in local_ipv4_addresses()]
