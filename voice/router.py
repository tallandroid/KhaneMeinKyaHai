"""
router.py — FastAPI router for meal plan slot queries.

Endpoints:
  GET /meal-plan/slot/{slot_alias}?user_id=user-001
      Returns meal details for a specific slot today.
      Supports natural-language aliases: "afternoon" → lunch, "morning" → breakfast, etc.

  GET /meal-plan/today?user_id=user-001
      Returns the full 5-slot plan for today.

  GET /meal-plan/slots
      Lists all valid slot names and their aliases.
"""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Any, Optional

from voice.meal_query import (
    CANONICAL_SLOTS,
    SLOT_ALIASES,
    SLOT_LABELS,
    get_slot_data,
    get_today_plan_entry,
    resolve_slot,
)

router = APIRouter(prefix="/meal-plan", tags=["meal-plan"])


class SlotResponse(BaseModel):
    date: str
    user_id: str
    slot: str
    recipe_name: str
    description: str
    estimated_calories: int
    protein_g: float
    carbs_g: float
    fat_g: float
    fiber_g: float
    prep_time: int
    cook_time: int
    ingredients: list[str]
    spoken_summary: str


class TodayResponse(BaseModel):
    date: str
    user_id: str
    plan: dict[str, Any]
    nutrition_report: Optional[dict[str, Any]]


@router.get("/slot/{slot_alias}", response_model=SlotResponse)
def get_meal_slot(
    slot_alias: str,
    user_id: str = Query(default="user-001", description="User ID"),
):
    """
    Get today's meal for a specific slot.

    `slot_alias` accepts natural-language names:
    - **breakfast / morning**
    - **post_breakfast / mid-morning / second breakfast**
    - **lunch / afternoon / noon / midday**
    - **evening_snack / evening / snack / tea**
    - **dinner / night / supper**
    """
    canonical = resolve_slot(slot_alias)
    if canonical is None:
        valid = sorted(set(SLOT_ALIASES.keys()))
        raise HTTPException(
            status_code=400,
            detail=f"Unknown slot '{slot_alias}'. Valid values: {', '.join(valid)}",
        )

    result = get_slot_data(slot_alias, user_id)
    if result is None:
        raise HTTPException(
            status_code=404,
            detail=f"No meal plan found for today. Run the pipeline first (python run_agent.py).",
        )

    slot_data = result["data"]
    label = SLOT_LABELS.get(canonical, canonical)
    recipe_name = slot_data.get("recipe_name", "")
    calories = slot_data.get("estimated_calories", 0)
    protein = round(slot_data.get("protein_g", 0))

    spoken = (
        f"For {label.lower()} today, you have {recipe_name}. "
        f"That's {calories} calories and {protein} grams of protein."
    )

    return SlotResponse(
        date=result["date"],
        user_id=user_id,
        slot=canonical,
        recipe_name=recipe_name,
        description=slot_data.get("description", ""),
        estimated_calories=calories,
        protein_g=slot_data.get("protein_g", 0),
        carbs_g=slot_data.get("carbs_g", 0),
        fat_g=slot_data.get("fat_g", 0),
        fiber_g=slot_data.get("fiber_g", 0),
        prep_time=slot_data.get("prep_time", 0),
        cook_time=slot_data.get("cook_time", 0),
        ingredients=slot_data.get("ingredients", []),
        spoken_summary=spoken,
    )


@router.get("/today", response_model=TodayResponse)
def get_today_full(
    user_id: str = Query(default="user-001", description="User ID"),
):
    """Get the full 5-slot meal plan for today."""
    entry = get_today_plan_entry(user_id)
    if entry is None:
        raise HTTPException(
            status_code=404,
            detail="No meal plan found for today. Run the pipeline first (python run_agent.py).",
        )
    return TodayResponse(
        date=entry["date"],
        user_id=user_id,
        plan=entry.get("plan", {}),
        nutrition_report=entry.get("nutrition_report"),
    )


@router.get("/slots")
def list_slots():
    """List all canonical slot names and their accepted aliases."""
    grouped: dict[str, list[str]] = {slot: [] for slot in CANONICAL_SLOTS}
    for alias, canonical in SLOT_ALIASES.items():
        if alias != canonical:
            grouped[canonical].append(alias)
    return {
        "slots": [
            {"slot": slot, "label": SLOT_LABELS[slot], "aliases": aliases}
            for slot, aliases in grouped.items()
        ]
    }
