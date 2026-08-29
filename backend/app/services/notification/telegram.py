import httpx

from app.config import settings


def send_telegram_message(text: str) -> bool:
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        return False

    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    try:
        response = httpx.post(
            url,
            json={
                "chat_id": settings.telegram_chat_id,
                "text": text,
                "parse_mode": "HTML",
            },
            timeout=10,
        )
        return response.status_code == 200
    except httpx.HTTPError:
        return False


def format_alert_message(rule_name: str, severity: str, device_name: str, message: str) -> str:
    emoji = {"critical": "🔴", "warning": "🟡", "info": "🔵"}.get(severity, "⚪")
    return (
        f"{emoji} <b>NETWORK ALERT</b>\n\n"
        f"<b>Device:</b> {device_name}\n"
        f"<b>Rule:</b> {rule_name}\n\n"
        f"{message}"
    )
