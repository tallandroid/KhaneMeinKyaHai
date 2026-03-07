"""
Telegram Publisher — dispatches the formatted daily meal plan to a Telegram chat.

STATUS: ACTIVE (credentials) / STUBBED (no credentials)
  - Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env to activate.
  - Without a token, messages are printed to console (no-op dispatch).

Feedback buttons (inline keyboard):
  When credentials are configured, the plan message includes inline buttons:
    [👍 Looks great!]  [👎 Swap a slot]  [🔄 New plan]
  These are handled by the TelegramFeedbackHandler in feedback/telegram_feedback.py.
"""

import logging
import os

logger = logging.getLogger(__name__)

# Callback data prefixes used by TelegramFeedbackHandler
_CB_APPROVE = "feedback:approve"
_CB_SWAP = "feedback:swap"
_CB_REGENERATE = "feedback:regenerate"


def _build_inline_keyboard(date: str) -> dict:
    """Build the inline keyboard markup for meal plan feedback."""
    return {
        "inline_keyboard": [
            [
                {"text": "👍 Looks great!", "callback_data": f"{_CB_APPROVE}:{date}"},
                {"text": "👎 Swap a slot", "callback_data": f"{_CB_SWAP}:{date}"},
            ],
            [
                {"text": "🔄 Regenerate plan", "callback_data": f"{_CB_REGENERATE}:{date}"},
            ],
        ]
    }


def send_telegram_message(message: str, user_profile: dict, date: str | None = None) -> dict:
    """
    Send message to Telegram with optional inline feedback keyboard.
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
        payload: dict = {
            "chat_id": chat_id,
            "text": message,
            "parse_mode": "Markdown",
        }

        # Attach inline feedback keyboard when a date context is available
        if date:
            payload["reply_markup"] = _build_inline_keyboard(date)

        response = requests.post(api_url, json=payload, timeout=10)
        response.raise_for_status()
        logger.info(f"Telegram: message sent successfully to chat_id={chat_id}")
        return {"status": "sent", "channel": "telegram", "chat_id": chat_id}

    except Exception as exc:
        logger.error(f"Telegram: failed to send message — {exc}")
        return {"status": "error", "channel": "telegram", "error": str(exc)}
