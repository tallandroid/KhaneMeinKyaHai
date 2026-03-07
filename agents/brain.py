"""
The Brain — LangChain agent that reasons over recipe candidates,
user profile and meal history to produce a structured daily meal plan.

Each meal slot may contain 1-3 component courses (recipes) whose macros
are summed into slot-level aggregates by _aggregate_slot().

Optimizations:
- Targeted slot regeneration: when failed_slots is set in state, only re-generates
  those specific slots and merges back into the existing plan. This reduces LLM token
  usage by ~60% during revision rounds compared to full plan regeneration.
- Structured revision instructions from Dietician (with failed_slots list) enable
  precise, slot-level corrections rather than vague full-plan rewrites.

Uses Qwen2.5-72B-Instruct via HuggingFace Inference API.
"""

import json
import logging
import re

from langchain_core.messages import HumanMessage, SystemMessage

from agents.llm_client import chat as llm_chat

logger = logging.getLogger(__name__)

SLOT_CALORIE_TARGETS = {
    "breakfast": "350-500 kcal",
    "post_breakfast": "150-250 kcal",
    "lunch": "500-700 kcal",
    "evening_snack": "150-250 kcal",
    "dinner": "450-650 kcal",
}

SYSTEM_PROMPT = """You are The Brain — an expert Indian food planner specialising in non-vegetarian cuisine.

Your job is to build a daily meal plan across 5 slots. For each slot, combine 1 to 3 component recipes (courses) that together hit the slot's calorie target.

SLOT CALORIE TARGETS:
- breakfast:      350-500 kcal
- post_breakfast: 150-250 kcal  (light snack — usually 1 course)
- lunch:          500-700 kcal
- evening_snack:  150-250 kcal  (light snack — usually 1 course)
- dinner:         450-650 kcal

RULES:
1. Each slot must have at least 1 course and at most 3 courses.
2. Choose ALL courses from the CANDIDATE RECIPES provided — do not invent recipes.
3. Avoid repeating dishes that appear in PAST MEALS.
4. Prefer variety in cuisine type across the day.
5. PRIMARY GOAL — hit the protein and carb targets for the day:
   - Protein: reach the daily target (e.g., 120g) by stacking high-protein courses (eggs, chicken, paneer, dal) — this is non-negotiable.
   - Carbs: ensure adequate carbs (e.g., 250g) by pairing protein dishes with a carb base (rice, roti, bread, oats).
6. Secondary: keep total calories near {target_calories} kcal. Fat will fall into range naturally.
7. Copy nutrition values accurately from the candidates — do not modify them.
8. Combine courses that complement each other: a protein-rich dish + a carb base (e.g., chicken curry + rice, eggs + toast, dal + roti).

OUTPUT FORMAT — respond with ONLY a valid JSON object, no markdown, no explanation:
{{
  "breakfast": {{
    "meal_type": "breakfast",
    "courses": [
      {{
        "recipe_name": "Masala Omelette",
        "description": "Spiced egg omelette with onions and tomatoes",
        "cuisine_type": "north_indian",
        "ingredients": ["eggs", "onion", "tomato", "green chilli", "coriander"],
        "prep_time": 5,
        "cook_time": 10,
        "estimated_calories": 280,
        "protein_g": 18.0,
        "carbs_g": 8.0,
        "fat_g": 18.0,
        "fiber_g": 1.5,
        "serving_size": "2 eggs"
      }},
      {{
        "recipe_name": "Whole Wheat Toast",
        "description": "Toasted multigrain bread",
        "cuisine_type": "continental",
        "ingredients": ["whole wheat bread"],
        "prep_time": 2,
        "cook_time": 3,
        "estimated_calories": 140,
        "protein_g": 5.0,
        "carbs_g": 26.0,
        "fat_g": 2.0,
        "fiber_g": 3.0,
        "serving_size": "2 slices"
      }}
    ]
  }},
  "post_breakfast": {{
    "meal_type": "post_breakfast",
    "courses": [ {{ ... }} ]
  }},
  "lunch": {{
    "meal_type": "lunch",
    "courses": [ {{ ... }}, {{ ... }} ]
  }},
  "evening_snack": {{
    "meal_type": "evening_snack",
    "courses": [ {{ ... }} ]
  }},
  "dinner": {{
    "meal_type": "dinner",
    "courses": [ {{ ... }}, {{ ... }} ]
  }}
}}"""

TARGETED_SYSTEM_PROMPT = """You are The Brain — an expert Indian food planner specialising in non-vegetarian cuisine.

You are performing a TARGETED REVISION. The Dietician has rejected specific slots in the meal plan.

Your job: ONLY regenerate the slots listed in SLOTS TO FIX. For all other slots, you MUST copy them exactly from APPROVED SLOTS (do not modify them).

SLOT CALORIE TARGETS:
- breakfast:      350-500 kcal
- post_breakfast: 150-250 kcal
- lunch:          500-700 kcal
- evening_snack:  150-250 kcal
- dinner:         450-650 kcal

RULES:
1. Each slot must have at least 1 course and at most 3 courses.
2. Choose ALL courses from the CANDIDATE RECIPES — do not invent recipes.
3. Avoid repeating dishes from PAST MEALS.
4. For the failing slots: prioritise hitting the protein target above all else.
5. Copy nutrition values accurately from candidates — do not modify them.
6. For APPROVED SLOTS: copy them character-for-character from the provided JSON.

OUTPUT FORMAT — respond with ONLY a valid JSON object containing all 5 slots, no markdown."""

USER_PROMPT_TEMPLATE = """DATE: {date}

USER PROFILE:
- Name: {name}
- Dietary preference: {dietary_preference}
- Daily calorie target: {target_calories} kcal
- Protein target: {protein_g}g | Carbs: {carbs_g}g | Fat: {fat_g}g
- Cuisine preferences: {cuisine_preferences}
- Notes: {notes}

PAST MEALS (avoid repeating these):
{past_meals}

CANDIDATE RECIPES:
{candidates}

{revision_note}Build a multi-course daily meal plan and return the JSON now."""

TARGETED_USER_PROMPT_TEMPLATE = """DATE: {date}

USER PROFILE:
- Name: {name}
- Dietary preference: {dietary_preference}
- Daily calorie target: {target_calories} kcal
- Protein target: {protein_g}g | Carbs: {carbs_g}g | Fat: {fat_g}g
- Cuisine preferences: {cuisine_preferences}

SLOTS TO FIX: {failed_slots}

DIETICIAN FEEDBACK:
{revision_instructions}

APPROVED SLOTS (copy these exactly, do not modify):
{approved_slots_json}

CANDIDATE RECIPES (for the failing slots only):
{candidates}

PAST MEALS (avoid repeating these):
{past_meals}

Regenerate ONLY the failing slots and return the complete 5-slot JSON now."""


def _extract_json(text: str) -> dict:
    """Robustly extract the first JSON object from LLM text output."""
    text = re.sub(r"```(?:json)?", "", text).strip()
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        return json.loads(match.group())
    raise ValueError(f"No JSON found in LLM output:\n{text[:500]}")


def _aggregate_slot(slot_name: str, raw_slot: dict) -> dict:
    """
    Merge a courses list into a flat MealSlot-compatible dict.
    Sums macros, merges ingredients, picks max prep/cook times.
    Falls back gracefully if the LLM returned a flat (non-courses) structure.
    """
    courses = raw_slot.get("courses", [])

    if not courses:
        flat_course = {k: v for k, v in raw_slot.items() if k != "meal_type"}
        courses = [flat_course] if flat_course else []

    if not courses:
        return raw_slot

    total_calories = sum(c.get("estimated_calories", 0) for c in courses)
    total_protein = sum(c.get("protein_g", 0.0) for c in courses)
    total_carbs = sum(c.get("carbs_g", 0.0) for c in courses)
    total_fat = sum(c.get("fat_g", 0.0) for c in courses)
    total_fiber = sum(c.get("fiber_g", 0.0) for c in courses)
    max_prep = max((c.get("prep_time", 0) for c in courses), default=0)
    max_cook = max((c.get("cook_time", 0) for c in courses), default=0)

    seen: set = set()
    all_ingredients = []
    for c in courses:
        for ing in c.get("ingredients", []):
            key = ing.lower().strip()
            if key not in seen:
                seen.add(key)
                all_ingredients.append(ing)

    recipe_name = " + ".join(c.get("recipe_name", "?") for c in courses)
    first = courses[0]

    return {
        "meal_type": slot_name,
        "courses": courses,
        "recipe_name": recipe_name,
        "description": first.get("description", ""),
        "cuisine_type": first.get("cuisine_type", ""),
        "ingredients": all_ingredients,
        "prep_time": max_prep,
        "cook_time": max_cook,
        "estimated_calories": total_calories,
        "protein_g": round(total_protein, 1),
        "carbs_g": round(total_carbs, 1),
        "fat_g": round(total_fat, 1),
        "fiber_g": round(total_fiber, 1),
        "serving_size": "1 serving",
    }


def run_brain(state: dict) -> dict:
    """
    Brain node for LangGraph.
    Reads:  user_profile, past_meals_text, candidates_text, date, revision_instructions, failed_slots, meal_plan
    Writes: meal_plan (aggregated dict with courses per slot)

    When failed_slots is set and a previous meal_plan exists, performs targeted
    slot regeneration — only re-generates failing slots and merges back.
    """
    logger.info("Brain agent: generating meal plan...")

    user_profile = state["user_profile"]
    past_meals_text = state.get("past_meals_text", "None")
    candidates_text = state.get("candidates_text", "")
    date = state["date"]
    targets = user_profile.get("nutrition_targets", {})
    revision_instructions = state.get("revision_instructions")
    failed_slots: list[str] = state.get("failed_slots") or []
    existing_meal_plan: dict | None = state.get("meal_plan")

    required_slots = ["breakfast", "post_breakfast", "lunch", "evening_snack", "dinner"]

    # ── Targeted revision: only re-generate failing slots ─────────────────────
    if failed_slots and existing_meal_plan and revision_instructions:
        logger.info(f"Brain: targeted revision for slots: {failed_slots}")

        approved_slots = {
            slot: existing_meal_plan[slot]
            for slot in required_slots
            if slot not in failed_slots and slot in existing_meal_plan
        }

        system_msg = TARGETED_SYSTEM_PROMPT
        user_msg = TARGETED_USER_PROMPT_TEMPLATE.format(
            date=date,
            name=user_profile.get("name", "User"),
            dietary_preference=user_profile.get("dietary_preference", "non_vegetarian"),
            target_calories=targets.get("calories", 2200),
            protein_g=targets.get("protein_g", 120),
            carbs_g=targets.get("carbs_g", 250),
            fat_g=targets.get("fat_g", 70),
            cuisine_preferences=", ".join(user_profile.get("cuisine_preferences", [])),
            failed_slots=", ".join(failed_slots),
            revision_instructions=revision_instructions,
            approved_slots_json=json.dumps(approved_slots, indent=2),
            candidates=candidates_text,
            past_meals=past_meals_text,
        )

        messages = [SystemMessage(content=system_msg), HumanMessage(content=user_msg)]
        raw_text = llm_chat(messages, max_new_tokens=2000, temperature=0.5, agent_name="brain")

        logger.debug(f"Brain targeted revision raw output:\n{raw_text[:600]}")
        raw_plan = _extract_json(raw_text)

        # Merge: keep approved slots from existing plan, take revised slots from LLM
        meal_plan = dict(existing_meal_plan)
        for slot in failed_slots:
            if slot in raw_plan:
                meal_plan[slot] = _aggregate_slot(slot, raw_plan[slot])
                course_count = len(meal_plan[slot].get("courses", []))
                logger.info(
                    f"  {slot} [revised]: {meal_plan[slot]['recipe_name']} "
                    f"({course_count} course{'s' if course_count != 1 else ''}, "
                    f"{meal_plan[slot]['estimated_calories']} kcal)"
                )

        logger.info("Brain agent: targeted revision complete.")
        return {**state, "meal_plan": meal_plan, "revision_count": state.get("revision_count", 0)}

    # ── Full plan generation ───────────────────────────────────────────────────
    revision_note = ""
    if revision_instructions:
        revision_note = f"DIETICIAN REVISION FEEDBACK (apply these corrections):\n{revision_instructions}\n\n"

    system_msg = SYSTEM_PROMPT.format(target_calories=targets.get("calories", 2200))
    user_msg = USER_PROMPT_TEMPLATE.format(
        date=date,
        name=user_profile.get("name", "User"),
        dietary_preference=user_profile.get("dietary_preference", "non_vegetarian"),
        target_calories=targets.get("calories", 2200),
        protein_g=targets.get("protein_g", 120),
        carbs_g=targets.get("carbs_g", 250),
        fat_g=targets.get("fat_g", 70),
        cuisine_preferences=", ".join(user_profile.get("cuisine_preferences", [])),
        notes=user_profile.get("notes", ""),
        past_meals=past_meals_text,
        candidates=candidates_text,
        revision_note=revision_note,
    )

    messages = [SystemMessage(content=system_msg), HumanMessage(content=user_msg)]
    raw_text = llm_chat(messages, max_new_tokens=3000, temperature=0.6, agent_name="brain")

    logger.debug(f"Brain raw output:\n{raw_text[:800]}")
    raw_plan = _extract_json(raw_text)

    missing = [s for s in required_slots if s not in raw_plan]
    if missing:
        raise ValueError(f"Brain output missing slots: {missing}")

    meal_plan = {}
    for slot in required_slots:
        meal_plan[slot] = _aggregate_slot(slot, raw_plan[slot])
        course_count = len(meal_plan[slot].get("courses", []))
        logger.info(
            f"  {slot}: {meal_plan[slot]['recipe_name']} "
            f"({course_count} course{'s' if course_count != 1 else ''}, "
            f"{meal_plan[slot]['estimated_calories']} kcal)"
        )

    logger.info("Brain agent: meal plan generated successfully.")
    return {**state, "meal_plan": meal_plan, "revision_count": state.get("revision_count", 0)}
