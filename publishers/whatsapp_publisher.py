"""
WhatsApp Publisher — dispatches the formatted daily meal plan via WhatsApp.

STATUS: STUBBED (interface only)
  - Uses Twilio WhatsApp Sandbox API.
  - Set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_WHATSAPP_FROM,
    and WHATSAPP_TO_NUMBER in .env to activate.
  - Without credentials, this is a no-op.

To activate:
  1. Create a Twilio account (free tier available).
  2. Enable WhatsApp Sandbox in Twilio console.
  3. Add credentials to .env.
"""

import logging
import os

logger = logging.getLogger(__name__)


def send_whatsapp_message(message: str, user_profile: dict) -> dict:
    """
    Send message to WhatsApp via Twilio.
    No-ops when credentials are not configured.
    """
    account_sid = os.getenv("TWILIO_ACCOUNT_SID")
    auth_token = os.getenv("TWILIO_AUTH_TOKEN")
    from_number = os.getenv("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886")  # Twilio sandbox default
    to_number = os.getenv("WHATSAPP_TO_NUMBER")

    if not all([account_sid, auth_token, to_number]):
        logger.info(
            "WhatsApp: Twilio credentials not configured — skipping dispatch (stubbed)."
        )
        return {"status": "stubbed", "channel": "whatsapp", "reason": "no credentials"}

    try:
        from twilio.rest import Client

        client = Client(account_sid, auth_token)

        # Twilio WhatsApp accepts plain text (no Markdown)
        plain_message = message.replace("*", "").replace("_", "").replace("`", "")

        msg = client.messages.create(
            from_=from_number,
            body=plain_message[:1500],  # WhatsApp limit
            to=f"whatsapp:{to_number}",
        )
        logger.info(f"WhatsApp: message sent, SID={msg.sid}")
        return {"status": "sent", "channel": "whatsapp", "sid": msg.sid}

    except Exception as exc:
        logger.error(f"WhatsApp: failed to send message — {exc}")
        return {"status": "error", "channel": "whatsapp", "error": str(exc)}
