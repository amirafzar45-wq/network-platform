import socket

from icmplib import ping as icmp_ping

# Ports that hint at a device's role/vendor (section 3: TCP Service Detection)
COMMON_PORTS = {
    22: "ssh",
    23: "telnet",
    80: "http",
    443: "https",
    8291: "mikrotik_winbox",
    8728: "mikrotik_api",
    8729: "mikrotik_api_ssl",
    161: "snmp",
}


def is_alive(ip: str, timeout: float = 1.0) -> bool:
    try:
        result = icmp_ping(ip, count=1, timeout=timeout, privileged=False)
        return result.is_alive
    except Exception:
        return False


def scan_ports(ip: str, ports: list[int] | None = None, timeout: float = 0.3) -> list[int]:
    ports = ports or list(COMMON_PORTS.keys())
    open_ports = []
    for port in ports:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            try:
                if sock.connect_ex((ip, port)) == 0:
                    open_ports.append(port)
            except Exception:
                pass
    return open_ports


def guess_is_mikrotik(open_ports: list[int]) -> bool:
    return 8728 in open_ports or 8291 in open_ports or 8729 in open_ports
