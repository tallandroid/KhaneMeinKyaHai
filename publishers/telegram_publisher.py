"""
Telegram Publisher — dispatches the formatted daily meal plan to a Telegram chat.

STATUS: STUBBED
  - Interface is fully wired and ready.
  - Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env to activate.
  - Without a token, messages are printed to console (no-op dispatch).

Real integration uses python-telegram-bot (async).
"""

import logging
import os

logger = logging.getLogger(__name__)


def send_telegram_message(message: str, user_profile: dict) -> dict:
    """
    Send message to Telegram.
    Falls back to console logging when credentials are not configured.
    """
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID") or user_profile.get("telegram_chat_id")

    if not bot_token or not chat_id:
        logger.info(
            "Telegram: no TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID configured — "
            "skipping real dispatch (console output already shown)."
        )
        return {"status": "stubbed", "channel": "telegram", "reason": "no credentials"}

    try:
        import requests

        api_url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        payload = {
            "chat_id": chat_id,
            "text": message,
            "parse_mode": "Markdown",
        }
        response = requests.post(api_url, json=payload, timeout=10)
        response.raise_for_status()
        logger.info(f"Telegram: message sent successfully to chat_id={chat_id}")
        return {"status": "sent", "channel": "telegram", "chat_id": chat_id}

    except Exception as exc:
        logger.error(f"Telegram: failed to send message — {exc}")
        return {"status": "error", "channel": "telegram", "error": str(exc)}
