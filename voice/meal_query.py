"""
meal_query.py — core logic for looking up today's meal plan by slot.

Reads from data/memory/meal_history.json (written by the multi-agent pipeline).
Supports natural-language slot aliases ("afternoon" → "lunch", etc.).
"""

import json
import logging
from datetime import date
from pathlib import Path

logger = logging.getLogger(__name__)

MEMORY_FILE = Path(__file__).parent.parent / "data" / "memory" / "meal_history.json"

# All slot aliases → canonical slot key
SLOT_ALIASES: dict[str, str] = {
    "breakfast": "breakfast",
    "morning": "breakfast",
    "post_breakfast": "post_breakfast",
    "post breakfast": "post_breakfast",
    "mid-morning": "post_breakfast",
    "mid morning": "post_breakfast",
    "second breakfast": "post_breakfast",
    "lunch": "lunch",
    "afternoon": "lunch",
    "noon": "lunch",
    "midday": "lunch",
    "evening_snack": "evening_snack",
    "evening snack": "evening_snack",
    "evening": "evening_snack",
    "snack": "evening_snack",
    "tea": "evening_snack",
    "tea time": "evening_snack",
    "dinner": "dinner",
    "night": "dinner",
    "supper": "dinner",
}

SLOT_LABELS: dict[str, str] = {
    "breakfast": "Breakfast",
    "post_breakfast": "Post-Breakfast",
    "lunch": "Lunch",
    "evening_snack": "Evening Snack",
    "dinner": "Dinner",
}

CANONICAL_SLOTS = list(SLOT_LABELS.keys())


def resolve_slot(alias: str) -> str | None:
    """Map a natural-language alias to a canonical slot key, or None if unknown."""
    return SLOT_ALIASES.get(alias.lower().strip())


def get_today_plan_entry(user_id: str = "user-001") -> dict | None:
    """
    Load today's meal plan entry from meal_history.json.
    Returns the raw history entry dict, or None if not found.
    """
    if not MEMORY_FILE.exists():
        logger.warning(f"meal_history.json not found at {MEMORY_FILE}")
        return None

    with open(MEMORY_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    today = date.today().isoformat()
    for entry in reversed(data.get("meals", [])):
        if entry.get("date") == today:
            return entry

    logger.info(f"No meal plan entry found for {today}")
    return None


def get_slot_data(slot_alias: str, user_id: str = "user-001") -> dict | None:
    """
    Return the meal slot data dict for today and the given slot alias.
    Returns None if the slot alias is unknown or no plan exists for today.
    """
    canonical = resolve_slot(slot_alias)
    if canonical is None:
        return None

    entry = get_today_plan_entry(user_id)
    if entry is None:
        return None

    slot = entry.get("plan", {}).get(canonical)
    if slot is None:
        return None

    return {"date": entry["date"], "slot": canonical, "data": slot}
