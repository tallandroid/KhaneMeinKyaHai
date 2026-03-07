"""
Data Module — single interface for all data sources:
  - Curated recipe dataset (primary, archetype-tagged)
  - Stub recipe dataset (supplementary)
  - ChromaDB RAG (optional, falls back to curated+stub when unavailable)
  - User profile
  - Agentic memory (JSON persistence for past meals)
  - Archetype registry
  - Supabase recipe affinity scores (optional, falls back gracefully)

Optimizations:
  - Expanded candidate pool: 8 candidates per slot (up from 4-5) for more variety
  - Protein-density sorting: protein-critical slots get high-protein candidates first
  - Slot failure pattern tracking: historically-failing slots get extra candidates
  - Affinity-aware sorting: Supabase recipe ratings boost/demote candidates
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

__all__ = [
    "get_user_profile", "get_past_meals", "get_recently_used_recipes",
    "fetch_candidate_recipes", "save_meal_plan",
    "format_candidates_for_prompt", "format_past_meals_for_prompt",
    "get_archetype_for_user", "filter_recipes_by_archetype",
    "get_archetype", "list_archetypes",
    "get_slot_failure_history",
]

MEAL_TYPES = ["breakfast", "post_breakfast", "lunch", "evening_snack", "dinner"]

# Protein-critical slots — sorted by protein density (high-protein first)
_PROTEIN_CRITICAL_SLOTS = {"breakfast", "lunch", "dinner"}

_MEAL_TYPE_REMAP = {
    "beverage": "post_breakfast",
    "dessert": "evening_snack",
    "lunch": "lunch",
}


def _load_recipe_book() -> list[dict]:
    """Load parsed recipe book JSON, normalize null macros, remap meal types."""
    if not RECIPE_BOOK_FILE.exists():
        return []
    with open(RECIPE_BOOK_FILE, "r", encoding="utf-8") as f:
        raw = json.load(f)

    normalized = []
    for r in raw:
        mt = r.get("meal_type", "lunch")
        r["meal_type"] = _MEAL_TYPE_REMAP.get(mt, mt)
        for field in ("protein_g", "carbs_g", "fat_g", "fiber_g"):
            if r.get(field) is None:
                r[field] = 0.0
        normalized.append(r)

    logger.debug(f"Loaded {len(normalized)} recipes from recipe book.")
    return normalized


RECIPE_BOOK_RECIPES: list[dict] = _load_recipe_book()


def _load_curated_recipes() -> list[dict]:
    try:
        from data.curated_recipes import CURATED_RECIPES
        return CURATED_RECIPES
    except ImportError:
        logger.debug("curated_recipes.py not yet available — skipping.")
        return []


CURATED_RECIPES: list[dict] = _load_curated_recipes()
_ALL_RECIPES: list[dict] = CURATED_RECIPES + RECIPE_BOOK_RECIPES + STUB_RECIPES


def _get_recipes_by_slot(slot: str) -> list[dict]:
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
        embedding = embedding_service.generate_embedding(f"{query} {meal_type}")

        import asyncio
        db_service = DatabaseService()

        async def _search():
            await db_service.initialize()
            filters = {}
            if meal_type:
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


def _protein_density(recipe: dict) -> float:
    """Protein per 100 kcal — higher is better for protein-critical slots."""
    cal = recipe.get("estimated_calories", 0)
    if cal <= 0:
        return 0.0
    return recipe.get("protein_g", 0.0) / cal * 100


def _get_affinity_scores(recipe_names: list[str]) -> dict[str, float]:
    """
    Fetch recipe affinity scores from Supabase.
    Returns a dict of {recipe_name: score (0.0-1.0)}.
    Falls back gracefully to empty dict (neutral scoring) if Supabase is unavailable.
    """
    if not recipe_names:
        return {}
    try:
        from feedback.supabase_ratings import get_affinity_scores
        return get_affinity_scores(recipe_names)
    except Exception as exc:
        logger.debug(f"Supabase affinity scores unavailable: {exc}")
        return {}


def _sort_by_affinity_and_protein(
    recipes: list[dict],
    slot: str,
    affinity_scores: dict[str, float],
) -> list[dict]:
    """
    Sort recipes for a slot by a combined score:
      - For protein-critical slots: 60% protein density + 40% affinity score
      - For other slots: 30% protein density + 70% affinity score
    Recipes with affinity < 0.3 are demoted to the end.
    """
    demoted = [r for r in recipes if affinity_scores.get(r.get("recipe_name", ""), 0.5) < 0.3]
    normal = [r for r in recipes if r not in demoted]

    def _score(r: dict) -> float:
        name = r.get("recipe_name", "")
        affinity = affinity_scores.get(name, 0.5)  # neutral default
        protein_d = _protein_density(r)
        # Normalise protein density roughly (0-5 range → 0-1)
        protein_norm = min(protein_d / 5.0, 1.0)
        if slot in _PROTEIN_CRITICAL_SLOTS:
            return 0.6 * protein_norm + 0.4 * affinity
        return 0.3 * protein_norm + 0.7 * affinity

    normal.sort(key=_score, reverse=True)
    demoted.sort(key=_score, reverse=True)
    return normal + demoted


# ─────────────────────────────────────────────────────────────────────────────
# Archetype helpers
# ─────────────────────────────────────────────────────────────────────────────

def get_archetype_for_user(user_profile: dict) -> Archetype | None:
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
    archetype_id = archetype.archetype_id
    pref = archetype.dietary_preference

    filtered: list[dict] = []
    for r in recipes:
        if archetype_id in r.get("avoid_for", []):
            continue
        diet_type = r.get("diet_type")
        if diet_type:
            if pref == "vegan" and diet_type not in ("vegan",):
                continue
            if pref == "vegetarian" and diet_type == "non_veg":
                continue
        filtered.append(r)

    suitable = [r for r in filtered if archetype_id in r.get("suitable_for", [])]
    neutral = [r for r in filtered if archetype_id not in r.get("suitable_for", [])]
    return suitable + neutral


# ─────────────────────────────────────────────────────────────────────────────
# Slot failure history
# ─────────────────────────────────────────────────────────────────────────────

def get_slot_failure_history(days: int = 7) -> dict[str, int]:
    """
    Return how many times each slot has failed Dietician validation in the last N days.
    Slots that fail frequently get extra candidates in fetch_candidate_recipes.
    """
    past = get_past_meals(days=days)
    failure_counts: dict[str, int] = {slot: 0 for slot in MEAL_TYPES}
    for entry in past:
        for slot in entry.get("nutrition_report", {}).get("failed_slots", []):
            if slot in failure_counts:
                failure_counts[slot] += 1
    return failure_counts


# ─────────────────────────────────────────────────────────────────────────────
# Public API — called by orchestrator nodes
# ─────────────────────────────────────────────────────────────────────────────

def get_user_profile() -> dict:
    with open(PROFILE_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def get_past_meals(days: int = 7) -> list[dict]:
    memory = _load_memory()
    cutoff = (datetime.today() - timedelta(days=days)).strftime("%Y-%m-%d")
    recent = [m for m in memory["meals"] if m.get("date", "") >= cutoff]
    return sorted(recent, key=lambda x: x["date"], reverse=True)


def get_recently_used_recipes(days: int = 3) -> set[str]:
    past = get_past_meals(days=days)
    used: set[str] = set()
    for day in past:
        plan = day.get("plan", {})
        for slot in MEAL_TYPES:
            slot_data = plan.get(slot, {})
            for course in slot_data.get("courses", []):
                name = course.get("recipe_name", "")
                if name:
                    used.add(name.lower())
            if not slot_data.get("courses"):
                name = slot_data.get("recipe_name", "")
                if name:
                    for part in name.split(" + "):
                        used.add(part.strip().lower())
    return used


def fetch_candidate_recipes(
    user_profile: dict,
    avoid_recipes: set[str] | None = None,
    candidates_per_slot: int = 8,
    archetype_id: str | None = None,
    failure_history: dict[str, int] | None = None,
) -> dict[str, list[dict]]:
    """
    Fetch candidate recipes for each meal slot.

    Changes from baseline:
    - Default candidates_per_slot raised to 8 (was 4-5) for more variety.
    - Slots with ≥3 failures in the last 7 days get 3 extra candidates.
    - Candidates sorted by combined protein-density + Supabase affinity score.
    - Protein-critical slots (breakfast, lunch, dinner) prioritise protein density.

    Priority:
      1. ChromaDB RAG (if available)
      2. Combined pool (curated + recipe book + stub), filtered by archetype.
    """
    avoid = avoid_recipes or set()
    candidates: dict[str, list[dict]] = {}
    fh = failure_history or {}

    cuisine_prefs = user_profile.get("cuisine_preferences", [])
    query_suffix = " ".join(cuisine_prefs[:2]) if cuisine_prefs else "indian"

    resolved_id = archetype_id or user_profile.get("archetype_id")
    archetype: Archetype | None = None
    if resolved_id:
        try:
            archetype = get_archetype(resolved_id)
        except KeyError:
            logger.warning(f"Unknown archetype '{resolved_id}' — proceeding without archetype filter.")

    # Collect all candidate recipe names for batch affinity lookup
    all_recipe_names: list[str] = [r.get("recipe_name", "") for r in _ALL_RECIPES]
    affinity_scores = _get_affinity_scores(all_recipe_names)

    for slot in MEAL_TYPES:
        # Slots that frequently fail get extra candidates
        slot_failures = fh.get(slot, 0)
        extra = 3 if slot_failures >= 3 else (1 if slot_failures >= 1 else 0)
        n = candidates_per_slot + extra

        diet_label = (
            "non vegetarian"
            if not archetype or archetype.dietary_preference == "non_vegetarian"
            else "vegetarian"
        )
        query = f"{slot} {query_suffix} {diet_label}"

        rag_results = _rag_search(query, slot, limit=n + 3)
        if rag_results:
            sorted_rag = _sort_by_affinity_and_protein(rag_results, slot, affinity_scores)
            candidates[slot] = sorted_rag[:n]
            continue

        slot_recipes = _get_recipes_by_slot(slot)
        if not slot_recipes:
            slot_recipes = get_recipes_by_meal_type(slot)

        if archetype:
            slot_recipes = filter_recipes_by_archetype(slot_recipes, archetype)

        fresh = [r for r in slot_recipes if r["recipe_name"].lower() not in avoid]
        if len(fresh) < n:
            fresh = slot_recipes  # reset if not enough fresh options

        sorted_fresh = _sort_by_affinity_and_protein(fresh, slot, affinity_scores)
        candidates[slot] = sorted_fresh[:n]

    return candidates


def save_meal_plan(
    date: str,
    plan: dict,
    nutrition_report: dict | None = None,
    revision_count: int = 0,
    failed_slots: list[str] | None = None,
) -> None:
    """Persist today's meal plan to agentic memory, including failure metadata."""
    memory = _load_memory()
    memory["meals"] = [m for m in memory["meals"] if m.get("date") != date]
    entry: dict[str, Any] = {"date": date, "plan": plan}
    if nutrition_report:
        entry["nutrition_report"] = nutrition_report
    # Persist optimization metadata for slot failure pattern learning
    entry["revision_count"] = revision_count
    if failed_slots is not None:
        # Write into nutrition_report so get_slot_failure_history() can read it
        if "nutrition_report" in entry:
            entry["nutrition_report"]["failed_slots"] = failed_slots
    memory["meals"].append(entry)
    memory["meals"] = sorted(memory["meals"], key=lambda x: x["date"], reverse=True)[:30]
    _save_memory(memory)
    logger.info(f"Saved meal plan for {date} to memory (revision_count={revision_count}).")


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
    if not past_meals:
        return "No previous meals recorded."
    lines = []
    for entry in past_meals[:5]:
        date = entry.get("date", "unknown")
        plan = entry.get("plan", {})
        dishes = [
            plan.get(slot, {}).get("recipe_name", "")
            for slot in MEAL_TYPES
            if plan.get(slot, {}).get("recipe_name")
        ]
        lines.append(f"  {date}: {' | '.join(dishes)}")
    return "\n".join(lines)
