"""LAN interface detection and UDP broadcast discovery for SMART GESTION."""

from __future__ import annotations

import json
import socket
from typing import Any


def detect_network_interfaces() -> list[dict[str, Any]]:
    """Return local IPv4 interfaces classified as wifi, ethernet, direct_ethernet, or loopback."""
    interfaces: list[dict[str, Any]] = []
    seen: set[str] = set()

    # Loopback is always present
    interfaces.append(
        {"name": "lo", "ip": "127.0.0.1", "kind": "loopback", "is_up": True}
    )
    seen.add("127.0.0.1")

    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = str(info[4][0])
            if ip in seen:
                continue
            seen.add(ip)
            kind = "direct_ethernet" if ip.startswith("169.254.") else "ethernet"
            interfaces.append({"name": hostname, "ip": ip, "kind": kind, "is_up": True})
    except OSError:
        pass

    # Best-effort primary outbound LAN IP via UDP socket (no packets sent)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            primary_ip = s.getsockname()[0]
            if primary_ip and primary_ip not in seen:
                seen.add(primary_ip)
                kind = "direct_ethernet" if primary_ip.startswith("169.254.") else "wifi"
                interfaces.append(
                    {"name": "primary", "ip": primary_ip, "kind": kind, "is_up": True}
                )
    except OSError:
        pass

    return interfaces


def build_discovery_payload(port: int = 8443, https: bool = True) -> bytes:
    """Build JSON beacon payload advertised on the local LAN."""
    return json.dumps(
        {
            "service": "smart-gestion",
            "version": "1.0.0",
            "port": port,
            "https": https,
            "hostname": socket.gethostname(),
        }
    ).encode("utf-8")
