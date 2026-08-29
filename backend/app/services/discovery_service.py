"""
Network discovery (section 3 of the spec).

V0.1 approach: ICMP sweep + common-port TCP scan to guess the device role/vendor.
SNMP/ARP/MAC-vendor lookup and full MikroTik-API-based discovery are left as
extension points (`_enrich_with_snmp`) for V1.
"""

import ipaddress
from concurrent.futures import ThreadPoolExecutor, as_completed

from app.schemas.device import DiscoveredHost
from app.utils.network import is_alive, scan_ports, guess_is_mikrotik


def discover_subnet(cidr: str, max_workers: int = 32) -> list[DiscoveredHost]:
    network = ipaddress.ip_network(cidr, strict=False)
    hosts = [str(ip) for ip in network.hosts()]

    alive_hosts: list[str] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(is_alive, ip): ip for ip in hosts}
        for future in as_completed(futures):
            ip = futures[future]
            if future.result():
                alive_hosts.append(ip)

    discovered: list[DiscoveredHost] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(scan_ports, ip): ip for ip in alive_hosts}
        for future in as_completed(futures):
            ip = futures[future]
            open_ports = future.result()
            discovered.append(
                DiscoveredHost(
                    ip_address=ip,
                    open_ports=open_ports,
                    likely_mikrotik=guess_is_mikrotik(open_ports),
                )
            )

    return sorted(discovered, key=lambda h: tuple(int(p) for p in h.ip_address.split(".")))
