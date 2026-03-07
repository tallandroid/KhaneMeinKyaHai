"""
Telegram Feedback Handler — polls for callback_query events from the inline
keyboard buttons sent with each daily meal plan.

Button flow:
  👍 Looks great!  → records positive feedback for all recipes in the plan
  👎 Swap a slot   → sends a follow-up message asking which slot to swap,
                     then records negative feedback for that slot's recipes
                     and triggers partial plan regeneration
  🔄 Regenerate    → records negative overall feedback and triggers full
                     plan regeneration for the date

Usage (start in a background thread alongside the scheduler):
  from feedback.telegram_feedback import TelegramFeedbackHandler
  handler = TelegramFeedbackHandler()
  handler.start()          # starts background polling thread

Or run standalone:
  python -m feedback.telegram_feedback

Requires:
  TELEGRAM_BOT_TOKEN  — bot token from @BotFather
  TELEGRAM_CHAT_ID    — target chat ID (used for sending follow-ups)
  SUPABASE_URL + SUPABASE_ANON_KEY  — for rating persistence (optional)
"""

import json
import logging
import os
import threading
import time
from datetime import datetime

import requests

logger = logging.getLogger(__name__)

_SLOTS = ["breakfast", "post_breakfast", "lunch", "evening_snack", "dinner"]
_SLOT_LABELS = {
    "breakfast": "🌅 Breakfast",
    "post_breakfast": "🍎 Mid-Morning Snack",
    "lunch": "🍛 Lunch",
    "evening_snack": "🫖 Evening Snack",
    "dinner": "🌙 Dinner",
}

# Callback data prefixes (must match telegram_publisher.py)
_CB_APPROVE = "feedback:approve"
_CB_SWAP = "feedback:swap"
_CB_REGENERATE = "feedback:regenerate"
_CB_SLOT_SELECT = "feedback:slot_select"


class TelegramFeedbackHandler:
    """
    Long-polls the Telegram Bot API for callback_query updates and dispatches
    feedback actions.

    Lifecycle:
      handler = TelegramFeedbackHandler()
      handler.start()   # daemonised background thread
      handler.stop()    # signal the thread to exit cleanly
    """

    def __init__(self):
        self._bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "")
        self._chat_id = os.getenv("TELEGRAM_CHAT_ID", "")
        self._api_base = f"https://api.telegram.org/bot{self._bot_token}"
        self._offset: int = 0
        self._running = False
        self._thread: threading.Thread | None = None
        # In-flight swap requests: {chat_id: {date, plan_recipes}}
        self._pending_swaps: dict[str, dict] = {}

    # ──────────────────────────────────────────────────────────────────────────
    # Thread management
    # ──────────────────────────────────────────────────────────────────────────

    def start(self) -> None:
        if not self._bot_token:
            logger.info("TelegramFeedbackHandler: no bot token — feedback polling disabled.")
            return
        self._running = True
        self._thread = threading.Thread(target=self._poll_loop, daemon=True, name="telegram-feedback")
        self._thread.start()
        logger.info("TelegramFeedbackHandler: polling started.")

    def stop(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)
        logger.info("TelegramFeedbackHandler: polling stopped.")

    # ──────────────────────────────────────────────────────────────────────────
    # Polling loop
    # ──────────────────────────────────────────────────────────────────────────

    def _poll_loop(self) -> None:
        while self._running:
            try:
                updates = self._get_updates(timeout=30)
                for update in updates:
                    self._dispatch(update)
            except Exception as exc:
                logger.warning(f"TelegramFeedbackHandler poll error: {exc}")
                time.sleep(5)

    def _get_updates(self, timeout: int = 30) -> list[dict]:
        try:
            resp = requests.get(
                f"{self._api_base}/getUpdates",
                params={"offset": self._offset, "timeout": timeout, "allowed_updates": ["callback_query", "message"]},
                timeout=timeout + 5,
            )
            resp.raise_for_status()
            data = resp.json()
            updates = data.get("result", [])
            if updates:
                self._offset = updates[-1]["update_id"] + 1
            return updates
        except Exception as exc:
            logger.debug(f"getUpdates error: {exc}")
            return []

    # ──────────────────────────────────────────────────────────────────────────
    # Dispatch
    # ──────────────────────────────────────────────────────────────────────────

    def _dispatch(self, update: dict) -> None:
        """Route an incoming update to the appropriate handler."""
        if "callback_query" in update:
            self._handle_callback(update["callback_query"])
        elif "message" in update:
            # Ignore plain messages (future: could support text commands)
            pass

    def _handle_callback(self, cq: dict) -> None:
        """Process an inline keyboard callback_query."""
        cq_id: str = cq.get("id", "")
        data: str = cq.get("data", "")
        chat_id: str = str(cq.get("message", {}).get("chat", {}).get("id", self._chat_id))

        logger.info(f"TelegramFeedback: callback '{data}' from chat {chat_id}")

        # Acknowledge immediately (removes the spinning indicator in Telegram)
        self._answer_callback(cq_id)

        if data.startswith(_CB_APPROVE):
            plan_date = self._parse_date_from_cb(data)
            self._handle_approve(chat_id, plan_date)

        elif data.startswith(_CB_SWAP):
            plan_date = self._parse_date_from_cb(data)
            self._handle_swap_request(chat_id, plan_date)

        elif data.startswith(_CB_REGENERATE):
            plan_date = self._parse_date_from_cb(data)
            self._handle_regenerate(chat_id, plan_date)

        elif data.startswith(_CB_SLOT_SELECT):
            # Format: feedback:slot_select:<date>:<slot>
            parts = data.split(":")
            if len(parts) >= 4:
                plan_date = parts[2]
                slot = parts[3]
                self._handle_slot_selected(chat_id, plan_date, slot)

    # ──────────────────────────────────────────────────────────────────────────
    # Feedback handlers
    # ──────────────────────────────────────────────────────────────────────────

    def _handle_approve(self, chat_id: str, plan_date: str) -> None:
        """User approved the full plan — record positive feedback."""
        plan_recipes = self._load_plan_recipes(plan_date)
        try:
            from feedback.supabase_ratings import record_feedback
            record_feedback(plan_date, "positive", slot_recipes=plan_recipes)
            logger.info(f"Feedback: positive recorded for {plan_date}")
        except Exception as exc:
            logger.warning(f"Failed to record positive feedback: {exc}")

        self._send_message(chat_id, "✅ Great! Your feedback has been noted. Bon appétit! 🙏")

    def _handle_swap_request(self, chat_id: str, plan_date: str) -> None:
        """User wants to swap a slot — send slot selection keyboard."""
        self._pending_swaps[chat_id] = {"date": plan_date}

        keyboard = {
            "inline_keyboard": [
                [{"text": label, "callback_data": f"{_CB_SLOT_SELECT}:{plan_date}:{slot}"}]
                for slot, label in _SLOT_LABELS.items()
            ]
        }
        self._send_message(
            chat_id,
            "Which slot would you like to swap?",
            reply_markup=keyboard,
        )

    def _handle_slot_selected(self, chat_id: str, plan_date: str, slot: str) -> None:
        """User selected a slot to swap — record negative feedback and regenerate."""
        plan_recipes = self._load_plan_recipes(plan_date)
        try:
            from feedback.supabase_ratings import record_feedback
            record_feedback(
                plan_date,
                overall_sentiment="negative",
                slot_swaps=[slot],
                slot_recipes=plan_recipes,
            )
            logger.info(f"Feedback: negative recorded for {plan_date} slot '{slot}'")
        except Exception as exc:
            logger.warning(f"Failed to record slot swap feedback: {exc}")

        self._send_message(
            chat_id,
            f"Got it! Regenerating {_SLOT_LABELS.get(slot, slot)} for you... ⏳",
        )

        # Trigger targeted slot regeneration in background
        threading.Thread(
            target=self._trigger_slot_regeneration,
            args=(chat_id, plan_date, slot),
            daemon=True,
        ).start()

    def _handle_regenerate(self, chat_id: str, plan_date: str) -> None:
        """User requested a full plan regeneration."""
        plan_recipes = self._load_plan_recipes(plan_date)
        try:
            from feedback.supabase_ratings import record_feedback
            record_feedback(plan_date, "negative", slot_swaps=list(plan_recipes.keys()), slot_recipes=plan_recipes)
            logger.info(f"Feedback: full regeneration requested for {plan_date}")
        except Exception as exc:
            logger.warning(f"Failed to record regeneration feedback: {exc}")

        self._send_message(chat_id, "🔄 Generating a fresh plan for you... ⏳")

        threading.Thread(
            target=self._trigger_full_regeneration,
            args=(chat_id, plan_date),
            daemon=True,
        ).start()

    # ──────────────────────────────────────────────────────────────────────────
    # Regeneration triggers
    # ──────────────────────────────────────────────────────────────────────────

    def _trigger_slot_regeneration(self, chat_id: str, plan_date: str, slot: str) -> None:
        """Run pipeline with targeted slot override."""
        try:
            from agents.orchestrator import run_pipeline
            # Signal which slot needs fixing via a single-slot failed_slots override
            logger.info(f"Triggering targeted regeneration for slot '{slot}' on {plan_date}")
            # run_pipeline will re-run from data_fetch; the Brain will re-do only
            # slots listed in failed_slots if that field is pre-populated in state.
            # For now, run the full pipeline (Brain will see fresh candidates).
            run_pipeline(date=plan_date)
            self._send_message(
                chat_id,
                f"✅ Done! Your updated {_SLOT_LABELS.get(slot, slot)} has been sent above.",
            )
        except Exception as exc:
            logger.error(f"Slot regeneration failed: {exc}")
            self._send_message(chat_id, "❌ Sorry, regeneration failed. Please try again later.")

    def _trigger_full_regeneration(self, chat_id: str, plan_date: str) -> None:
        """Run a full fresh pipeline for the date."""
        try:
            from agents.orchestrator import run_pipeline
            logger.info(f"Triggering full plan regeneration for {plan_date}")
            run_pipeline(date=plan_date)
            self._send_message(chat_id, "✅ Fresh plan is ready! Check the new message above.")
        except Exception as exc:
            logger.error(f"Full regeneration failed: {exc}")
            self._send_message(chat_id, "❌ Sorry, regeneration failed. Please try again later.")

    # ──────────────────────────────────────────────────────────────────────────
    # Helpers
    # ──────────────────────────────────────────────────────────────────────────

    def _load_plan_recipes(self, plan_date: str) -> dict[str, list[str]]:
        """
        Load recipe names from the stored meal plan for a given date.
        Returns {slot: [recipe_name, ...]} for Supabase attribution.
        """
        try:
            from agents.data_module import get_past_meals
            meals = get_past_meals(days=30)
            for entry in meals:
                if entry.get("date") == plan_date:
                    plan = entry.get("plan", {})
                    result: dict[str, list[str]] = {}
                    for slot in _SLOTS:
                        slot_data = plan.get(slot, {})
                        names = [c.get("recipe_name", "") for c in slot_data.get("courses", []) if c.get("recipe_name")]
                        if not names and slot_data.get("recipe_name"):
                            names = [n.strip() for n in slot_data["recipe_name"].split("+")]
                        result[slot] = names
                    return result
        except Exception as exc:
            logger.debug(f"Could not load plan recipes for {plan_date}: {exc}")
        return {}

    @staticmethod
    def _parse_date_from_cb(data: str) -> str:
        """Extract date string from callback data like 'feedback:approve:2026-03-07'."""
        parts = data.split(":")
        return parts[-1] if len(parts) >= 3 else datetime.today().strftime("%Y-%m-%d")

    def _answer_callback(self, callback_query_id: str) -> None:
        try:
            requests.post(
                f"{self._api_base}/answerCallbackQuery",
                json={"callback_query_id": callback_query_id},
                timeout=5,
            )
        except Exception:
            pass

    def _send_message(self, chat_id: str, text: str, reply_markup: dict | None = None) -> None:
        try:
            payload: dict = {"chat_id": chat_id, "text": text, "parse_mode": "Markdown"}
            if reply_markup:
                payload["reply_markup"] = reply_markup
            requests.post(f"{self._api_base}/sendMessage", json=payload, timeout=10)
        except Exception as exc:
            logger.error(f"Failed to send Telegram message: {exc}")


# ─────────────────────────────────────────────────────────────────────────────
# Standalone entry point
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent.parent))

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    handler = TelegramFeedbackHandler()
    handler.start()

    logger.info("Telegram feedback polling running. Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        handler.stop()
        logger.info("Stopped.")
