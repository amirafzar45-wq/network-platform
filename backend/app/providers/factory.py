from app.models.device import Device, Vendor
from app.providers.base.provider import NetworkDeviceProvider
from app.providers.mikrotik import MikroTikProvider


def get_provider(device: Device, password: str) -> NetworkDeviceProvider:
    """
    Returns a connected-but-not-yet-called provider instance for a device.
    Only MikroTik is implemented in V0.1; other vendors raise NotImplementedError
    so the rest of the platform can degrade gracefully (e.g. ICMP-only monitoring).
    """
    if device.vendor == Vendor.MIKROTIK:
        return MikroTikProvider(
            host=device.ip_address,
            username=device.api_username,
            password=password,
            port=device.api_port,
            use_tls=device.use_tls,
        )
    raise NotImplementedError(f"No provider implemented yet for vendor: {device.vendor}")
