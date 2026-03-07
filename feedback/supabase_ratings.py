"""
Supabase Recipe Ratings — tracks user sentiment per recipe to drive
affinity-aware candidate sorting in data_module.fetch_candidate_recipes().

Table schema (run once in Supabase SQL editor):
─────────────────────────────────────────────────────────────────────────────
  CREATE TABLE recipe_ratings (
      id            BIGSERIAL PRIMARY KEY,
      recipe_name   TEXT        NOT NULL,
      date          DATE        NOT NULL,
      sentiment     TEXT        NOT NULL CHECK (sentiment IN ('positive', 'negative')),
      slot          TEXT,
      user_id       TEXT        DEFAULT 'user-001',
      created_at    TIMESTAMPTZ DEFAULT NOW()
  );

  -- Index for fast per-recipe lookups
  CREATE INDEX idx_recipe_ratings_name ON recipe_ratings (recipe_name);
─────────────────────────────────────────────────────────────────────────────

Configuration (in .env):
  SUPABASE_URL=https://<project-ref>.supabase.co
  SUPABASE_ANON_KEY=<anon-public-key>

Usage:
  from feedback.supabase_ratings import record_feedback, get_affinity_scores, update_recipe_rating

All functions fall back gracefully when Supabase is not configured.
"""

import logging
import os
from datetime import date as date_type
from functools import lru_cache

logger = logging.getLogger(__name__)

_SUPABASE_URL = os.getenv("SUPABASE_URL", "")
_SUPABASE_KEY = os.getenv("SUPABASE_ANON_KEY", "")
_TABLE = "recipe_ratings"
_USER_ID = os.getenv("SUPABASE_USER_ID", "user-001")


@lru_cache(maxsize=1)
def _get_client():
    """Return a cached Supabase client, or None if not configured."""
    if not _SUPABASE_URL or not _SUPABASE_KEY:
        logger.debug("Supabase not configured — recipe affinity tracking disabled.")
        return None
    try:
        from supabase import create_client
        client = create_client(_SUPABASE_URL, _SUPABASE_KEY)
        logger.info("Supabase client initialised for recipe ratings.")
        return client
    except Exception as exc:
        logger.warning(f"Failed to initialise Supabase client: {exc}")
        return None


def record_feedback(
    plan_date: str,
    overall_sentiment: str,
    slot_swaps: list[str] | None = None,
    slot_recipes: dict[str, list[str]] | None = None,
) -> bool:
    """
    Record user feedback for a daily plan into Supabase.

    Args:
        plan_date:         ISO date string (e.g. "2026-03-07")
        overall_sentiment: "positive" or "negative"
        slot_swaps:        List of slot names the user requested to swap (negative signal)
        slot_recipes:      Mapping of slot → [recipe_names] for that date's plan.
                           Used to attribute positive/negative signals to specific recipes.

    Returns True if recorded successfully, False otherwise.
    """
    client = _get_client()
    if client is None:
        return False

    if slot_recipes is None:
        slot_recipes = {}

    rows: list[dict] = []

    if overall_sentiment == "positive":
        # Attribute positive signal to all recipes in the plan
        for slot, names in slot_recipes.items():
            for name in names:
                if name:
                    rows.append({
                        "recipe_name": name,
                        "date": plan_date,
                        "sentiment": "positive",
                        "slot": slot,
                        "user_id": _USER_ID,
                    })

    if slot_swaps:
        # Attribute negative signal to recipes in swapped slots
        for slot in slot_swaps:
            for name in slot_recipes.get(slot, []):
                if name:
                    rows.append({
                        "recipe_name": name,
                        "date": plan_date,
                        "sentiment": "negative",
                        "slot": slot,
                        "user_id": _USER_ID,
                    })

    if not rows:
        return True

    try:
        client.table(_TABLE).insert(rows).execute()
        logger.info(f"Supabase: recorded {len(rows)} rating(s) for {plan_date}.")
        return True
    except Exception as exc:
        logger.error(f"Supabase: failed to record feedback — {exc}")
        return False


def update_recipe_rating(recipe_name: str, sentiment: str, slot: str | None = None) -> bool:
    """
    Record a single recipe rating (used for individual swap/approve signals).

    Args:
        recipe_name: Name of the recipe
        sentiment:   "positive" or "negative"
        slot:        Meal slot the recipe belongs to (optional)

    Returns True if recorded successfully, False otherwise.
    """
    client = _get_client()
    if client is None:
        return False

    try:
        row = {
            "recipe_name": recipe_name,
            "date": str(date_type.today()),
            "sentiment": sentiment,
            "slot": slot,
            "user_id": _USER_ID,
        }
        client.table(_TABLE).insert(row).execute()
        logger.debug(f"Supabase: recorded {sentiment} rating for '{recipe_name}'.")
        return True
    except Exception as exc:
        logger.error(f"Supabase: failed to update recipe rating — {exc}")
        return False


def get_affinity_scores(recipe_names: list[str]) -> dict[str, float]:
    """
    Compute affinity scores for a list of recipes from Supabase rating history.

    Score = positive_count / (positive_count + negative_count)
    Recipes with no history get a neutral score of 0.5.

    Args:
        recipe_names: List of recipe names to score.

    Returns:
        Dict mapping recipe_name → float in [0.0, 1.0]
    """
    client = _get_client()
    if client is None:
        return {}

    if not recipe_names:
        return {}

    try:
        response = (
            client.table(_TABLE)
            .select("recipe_name, sentiment")
            .in_("recipe_name", recipe_names)
            .execute()
        )
        rows = response.data or []
    except Exception as exc:
        logger.warning(f"Supabase: failed to fetch affinity scores — {exc}")
        return {}

    # Aggregate counts per recipe
    counts: dict[str, dict[str, int]] = {}
    for row in rows:
        name = row.get("recipe_name", "")
        sentiment = row.get("sentiment", "")
        if name not in counts:
            counts[name] = {"positive": 0, "negative": 0}
        if sentiment in ("positive", "negative"):
            counts[name][sentiment] += 1

    scores: dict[str, float] = {}
    for name in recipe_names:
        if name not in counts:
            scores[name] = 0.5  # neutral — no history
        else:
            pos = counts[name]["positive"]
            neg = counts[name]["negative"]
            total = pos + neg
            scores[name] = pos / total if total > 0 else 0.5

    return scores


def get_recipe_affinity(recipe_name: str) -> float:
    """
    Convenience wrapper — return affinity score for a single recipe.
    Returns 0.5 (neutral) when Supabase is not configured or recipe has no history.
    """
    scores = get_affinity_scores([recipe_name])
    return scores.get(recipe_name, 0.5)
