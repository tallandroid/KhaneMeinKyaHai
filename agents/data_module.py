"""
Data Module — single interface for all data sources:
  - Curated recipe dataset (primary, archetype-tagged)
  - Stub recipe dataset (supplementary)
  - ChromaDB RAG (optional, falls back to curated+stub when unavailable)
  - User profile
  - Agentic memory (JSON persistence for past meals)
  - Archetype registry
"""

import json
import logging
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from data.stub_recipes import STUB_RECIPES, get_recipes_by_meal_type, search_recipes as stub_search
from data.archetypes import ARCHETYPES, get_archetype, list_archetypes
from models.archetype import Archetype

logger = logging.getLogger(__name__)

MEMORY_FILE = Path(__file__).parent.parent / "data" / "memory" / "meal_history.json"
PROFILE_FILE = Path(__file__).parent.parent / "data" / "user_profile.json"
RECIPE_BOOK_FILE = Path(__file__).parent.parent / "data" / "recipe_book_recipes.json"

# Re-export archetype helpers so callers only need to import from data_module
__all__ = [
    "get_user_profile", "get_past_meals", "get_recently_used_recipes",
    "fetch_candidate_recipes", "save_meal_plan",
    "format_candidates_for_prompt", "format_past_meals_for_prompt",
    "get_archetype_for_user", "filter_recipes_by_archetype",
    "get_archetype", "list_archetypes",
]

MEAL_TYPES = ["breakfast", "post_breakfast", "lunch", "evening_snack", "dinner"]

# Map PDF-extracted meal_types that don't match the 5 slots to the closest slot
_MEAL_TYPE_REMAP = {
    "beverage": "post_breakfast",
    "dessert": "evening_snack",
    "lunch": "lunch",   # also covers dinner in the PDF
}


def _load_recipe_book() -> list[dict]:
    """Load parsed recipe book JSON, normalize null macros, remap meal types."""
    if not RECIPE_BOOK_FILE.exists():
        return []
    with open(RECIPE_BOOK_FILE, "r", encoding="utf-8") as f:
        raw = json.load(f)

    normalized = []
    for r in raw:
        # Remap meal_type to one of the 5 slots
        mt = r.get("meal_type", "lunch")
        r["meal_type"] = _MEAL_TYPE_REMAP.get(mt, mt)

        # Replace null macros with 0.0 so the Brain can reason about them
        for field in ("protein_g", "carbs_g", "fat_g", "fiber_g"):
            if r.get(field) is None:
                r[field] = 0.0

        normalized.append(r)

    logger.debug(f"Loaded {len(normalized)} recipes from recipe book.")
    return normalized


# Eagerly load at import time (cheap — single JSON file read)
RECIPE_BOOK_RECIPES: list[dict] = _load_recipe_book()

# Load curated recipes (archetype-tagged, veg + non-veg, ~80 entries)
def _load_curated_recipes() -> list[dict]:
    try:
        from data.curated_recipes import CURATED_RECIPES
        return CURATED_RECIPES
    except ImportError:
        logger.debug("curated_recipes.py not yet available — skipping.")
        return []

CURATED_RECIPES: list[dict] = _load_curated_recipes()

# Combined pool: curated first (archetype-tagged), then recipe book, stub as fill-in
_ALL_RECIPES: list[dict] = CURATED_RECIPES + RECIPE_BOOK_RECIPES + STUB_RECIPES


def _get_recipes_by_slot(slot: str) -> list[dict]:
    """Return all recipes from the combined pool that match a meal slot."""
    return [r for r in _ALL_RECIPES if r.get("meal_type") == slot]


# ─────────────────────────────────────────────────────────────────────────────
# Internal helpers
# ─────────────────────────────────────────────────────────────────────────────

def _load_memory() -> dict:
    MEMORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    if not MEMORY_FILE.exists():
        return {"meals": []}
    with open(MEMORY_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_memory(data: dict) -> None:
    MEMORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(MEMORY_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def _rag_search(query: str, meal_type: str, limit: int) -> list[dict]:
    """Try ChromaDB RAG; fall back silently to stub data."""
    try:
        import sys
        sys.path.insert(0, str(Path(__file__).parent.parent))
        from src.services.database_service import DatabaseService
        from src.services.embedding_service import EmbeddingService

        embedding_service = EmbeddingService()
        # EmbeddingService.initialize() is async, call sync alternative
        embedding = embedding_service.generate_embedding(f"{query} {meal_type}")

        import asyncio
        db_service = DatabaseService()

        async def _search():
            await db_service.initialize()
            filters = {}
            if meal_type:
                # Normalise: post_breakfast -> snack for legacy data
                mapped = meal_type if meal_type != "post_breakfast" else "snack"
                filters["meal_type"] = mapped
            return await db_service.search_similar_recipes(
                query_embedding=embedding,
                limit=limit,
                filters=filters,
            )

        results = asyncio.run(_search())
        if results:
            logger.info(f"ChromaDB returned {len(results)} results for '{query}'")
            return results
    except Exception as exc:
        logger.debug(f"ChromaDB unavailable, using stub data: {exc}")
    return []


# ─────────────────────────────────────────────────────────────────────────────
# Archetype helpers
# ─────────────────────────────────────────────────────────────────────────────

def get_archetype_for_user(user_profile: dict) -> Archetype | None:
    """
    Resolve the archetype for a user profile.

    Looks up ``user_profile['archetype_id']`` in the archetype registry.
    Returns None if the field is absent or the ID is unrecognised (graceful
    degradation — callers should handle None and fall back to unfiltered recipes).
    """
    archetype_id = user_profile.get("archetype_id")
    if not archetype_id:
        return None
    try:
        return get_archetype(archetype_id)
    except KeyError:
        logger.warning(f"Unknown archetype_id '{archetype_id}' in user profile — ignoring.")
        return None


def filter_recipes_by_archetype(
    recipes: list[dict],
    archetype: Archetype,
) -> list[dict]:
    """
    Filter and sort a recipe list for archetype compatibility.

    Rules (in priority order):
      1. EXCLUDE  — recipe's ``avoid_for`` contains this archetype's ID (safety-critical)
      2. INCLUDE  — recipe's ``diet_type`` is compatible with the archetype's dietary preference
           - non_vegetarian archetype: all diet types are acceptable
           - vegetarian archetype: veg + vegan + jain + sattvic only (no non_veg)
           - vegan archetype: vegan only
      3. SORT     — recipes explicitly listed in ``suitable_for`` come first

    Recipes without the new ``diet_type`` / ``avoid_for`` / ``suitable_for`` fields
    (e.g., legacy stub recipes) are treated as neutral and kept as-is.

    Returns the filtered list with explicitly suitable recipes sorted first.
    """
    archetype_id = archetype.archetype_id
    pref = archetype.dietary_preference  # "non_vegetarian" | "vegetarian" | "vegan"

    filtered: list[dict] = []
    for r in recipes:
        # 1. Hard exclusion — safety-critical (e.g., raw papaya for pregnant)
        if archetype_id in r.get("avoid_for", []):
            continue

        # 2. Dietary preference filter (only applies when diet_type field is present)
        diet_type = r.get("diet_type")
        if diet_type:
            if pref == "vegan" and diet_type not in ("vegan",):
                continue
            if pref == "vegetarian" and diet_type == "non_veg":
                continue
            # non_vegetarian: accept all diet_types

        filtered.append(r)

    # 3. Sort: explicitly suitable first, then neutral
    suitable = [r for r in filtered if archetype_id in r.get("suitable_for", [])]
    neutral  = [r for r in filtered if archetype_id not in r.get("suitable_for", [])]
    return suitable + neutral


# ─────────────────────────────────────────────────────────────────────────────
# Public API — called by orchestrator nodes
# ─────────────────────────────────────────────────────────────────────────────

def get_user_profile() -> dict:
    """Return the stubbed user profile."""
    with open(PROFILE_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def get_past_meals(days: int = 7) -> list[dict]:
    """Return the last N days of meal plans from agentic memory."""
    memory = _load_memory()
    cutoff = (datetime.today() - timedelta(days=days)).strftime("%Y-%m-%d")
    recent = [m for m in memory["meals"] if m.get("date", "") >= cutoff]
    return sorted(recent, key=lambda x: x["date"], reverse=True)


def get_recently_used_recipes(days: int = 3) -> set[str]:
    """Return set of individual course names used in the last N days — avoid repetition."""
    past = get_past_meals(days=days)
    used: set[str] = set()
    for day in past:
        plan = day.get("plan", {})
        for slot in MEAL_TYPES:
            slot_data = plan.get(slot, {})
            # Multi-course: each course is tracked individually
            for course in slot_data.get("courses", []):
                name = course.get("recipe_name", "")
                if name:
                    used.add(name.lower())
            # Single-course fallback (old format or single dish)
            if not slot_data.get("courses"):
                name = slot_data.get("recipe_name", "")
                if name:
                    # Combined names like "Dish A + Dish B" — split and track each
                    for part in name.split(" + "):
                        used.add(part.strip().lower())
    return used


def fetch_candidate_recipes(
    user_profile: dict,
    avoid_recipes: set[str] | None = None,
    candidates_per_slot: int = 4,
    archetype_id: str | None = None,
) -> dict[str, list[dict]]:
    """
    Fetch candidate recipes for each meal slot.

    Priority:
      1. ChromaDB RAG (if available)
      2. Combined pool (curated + recipe book + stub), filtered by archetype
         when ``archetype_id`` is provided.

    The ``archetype_id`` parameter enables archetype-aware filtering:
    - Excludes recipes flagged in ``avoid_for`` (safety-critical)
    - Filters by dietary preference compatibility
    - Sorts explicitly suitable recipes to the front

    Existing callers that omit ``archetype_id`` are unaffected (default None).
    The archetype can also be resolved automatically from ``user_profile['archetype_id']``
    when ``archetype_id`` is not explicitly supplied.
    """
    avoid = avoid_recipes or set()
    candidates: dict[str, list[dict]] = {}

    cuisine_prefs = user_profile.get("cuisine_preferences", [])
    query_suffix = " ".join(cuisine_prefs[:2]) if cuisine_prefs else "indian"

    # Resolve archetype — explicit param wins; fall back to profile
    resolved_id = archetype_id or user_profile.get("archetype_id")
    archetype: Archetype | None = None
    if resolved_id:
        try:
            archetype = get_archetype(resolved_id)
        except KeyError:
            logger.warning(f"Unknown archetype '{resolved_id}' — proceeding without archetype filter.")

    for slot in MEAL_TYPES:
        diet_label = "non vegetarian" if not archetype or archetype.dietary_preference == "non_vegetarian" else "vegetarian"
        query = f"{slot} {query_suffix} {diet_label}"

        # Try RAG first
        rag_results = _rag_search(query, slot, limit=candidates_per_slot + 3)
        if rag_results:
            candidates[slot] = rag_results[:candidates_per_slot]
            continue

        # Fall back to combined pool (curated + recipe book + stub)
        slot_recipes = _get_recipes_by_slot(slot)
        if not slot_recipes:
            slot_recipes = get_recipes_by_meal_type(slot)

        # Apply archetype filter if available
        if archetype:
            slot_recipes = filter_recipes_by_archetype(slot_recipes, archetype)

        # Filter recently used, keeping at least candidates_per_slot
        fresh = [r for r in slot_recipes if r["recipe_name"].lower() not in avoid]
        if len(fresh) < candidates_per_slot:
            fresh = slot_recipes  # reset if not enough fresh options
        candidates[slot] = fresh[:candidates_per_slot]

    return candidates


def save_meal_plan(date: str, plan: dict, nutrition_report: dict | None = None) -> None:
    """Persist today's meal plan to agentic memory."""
    memory = _load_memory()
    # Remove existing entry for same date if any
    memory["meals"] = [m for m in memory["meals"] if m.get("date") != date]
    entry = {"date": date, "plan": plan}
    if nutrition_report:
        entry["nutrition_report"] = nutrition_report
    memory["meals"].append(entry)
    # Keep only last 30 days
    memory["meals"] = sorted(memory["meals"], key=lambda x: x["date"], reverse=True)[:30]
    _save_memory(memory)
    logger.info(f"Saved meal plan for {date} to memory.")


def format_candidates_for_prompt(candidates: dict[str, list[dict]]) -> str:
    """Render candidates dict into a human-readable string for LLM prompts."""
    lines = []
    for slot, recipes in candidates.items():
        lines.append(f"\n### {slot.upper().replace('_', ' ')} OPTIONS:")
        for r in recipes:
            lines.append(
                f"  - {r.get('recipe_name', r.get('metadata', {}).get('name', 'Unknown'))}"
                f" | {r.get('estimated_calories', '?')} kcal"
                f" | P:{r.get('protein_g', '?')}g C:{r.get('carbs_g', '?')}g F:{r.get('fat_g', '?')}g"
                f" | {r.get('cuisine_type', '')} | prep {r.get('prep_time', '?')}min"
            )
    return "\n".join(lines)


def format_past_meals_for_prompt(past_meals: list[dict]) -> str:
    """Render past meals into a human-readable string to avoid repetition."""
    if not past_meals:
        return "No previous meals recorded."
    lines = []
    for entry in past_meals[:5]:
        date = entry.get("date", "unknown")
        plan = entry.get("plan", {})
        dishes = [plan.get(slot, {}).get("recipe_name", "") for slot in MEAL_TYPES if plan.get(slot, {}).get("recipe_name")]
        lines.append(f"  {date}: {' | '.join(dishes)}")
    return "\n".join(lines)
