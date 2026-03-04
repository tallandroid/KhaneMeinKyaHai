"""
The Dietician — expert nutritionist subagent.

Receives the Brain's meal plan, validates it against the user's macro/micronutrient
targets, and either APPROVES it or REJECTS it with specific revision instructions
sent back to the Brain.

Max 2 revision cycles before force-approving (to avoid infinite loops).
"""

import json
import logging
import re
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

logger = logging.getLogger(__name__)

MAX_REVISIONS = 2

SYSTEM_PROMPT = """You are The Dietician — a certified nutritionist specialising in Indian non-vegetarian diets.

Your job is to review a proposed daily meal plan and validate it against the user's macro targets.

VALIDATION CHECKLIST (in priority order):
1. [CRITICAL] Protein ≥ 90% of target — muscle preservation/growth. Reject if missed.
2. [CRITICAL] Carbs within ±20% of target — primary energy source. Reject if missed.
3. [IMPORTANT] Total calories within ±15% of target.
4. [SECONDARY] Fat within ±30% of target — more lenient, fat is a secondary concern.
5. No meal slot is nutritionally empty or inappropriate for the time of day.
6. Meals are balanced across the day (not front-loaded or back-loaded excessively).

When writing revision_instructions: always specify which high-protein and/or high-carb courses to add or swap to fix deficits.

If the plan PASSES all checks, respond with:
{"approved": true, "issues": [], "revision_instructions": null, "dietician_notes": "Brief note on the plan quality."}

If the plan FAILS, respond with:
{"approved": false, "issues": ["issue1", "issue2"], "revision_instructions": "Specific instructions to the Brain on what to fix.", "dietician_notes": "Explanation."}

Respond with ONLY valid JSON, no markdown."""

USER_PROMPT_TEMPLATE = """USER NUTRITION TARGETS:
- Calories: {target_calories} kcal
- Protein: {target_protein}g
- Carbs: {target_carbs}g
- Fat: {target_fat}g
- Fiber: {target_fiber}g

PROPOSED MEAL PLAN TOTALS:
- Total Calories: {total_calories} kcal
- Total Protein: {total_protein}g
- Total Carbs: {total_carbs}g
- Total Fat: {total_fat}g
- Total Fiber: {total_fiber}g

MEAL PLAN DETAIL:
{meal_plan_detail}

Review this plan and respond with your JSON assessment now."""


def _get_llm():
    import os
    from langchain_huggingface import ChatHuggingFace, HuggingFaceEndpoint

    hf_token = os.getenv("HUGGINGFACE_API_KEY")
    if not hf_token:
        raise ValueError("HUGGINGFACE_API_KEY environment variable not set.")

    endpoint = HuggingFaceEndpoint(
        repo_id=os.getenv("LLM_MODEL", "Qwen/Qwen2.5-72B-Instruct"),
        huggingfacehub_api_token=hf_token,
        task="text-generation",
        max_new_tokens=1024,
        temperature=0.3,
        do_sample=True,
    )
    return ChatHuggingFace(llm=endpoint, verbose=False)


def _extract_json(text: str) -> dict:
    text = re.sub(r"```(?:json)?", "", text).strip()
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        return json.loads(match.group())
    raise ValueError(f"No JSON in dietician output:\n{text[:400]}")


def _compute_totals(meal_plan: dict) -> dict:
    """Sum macros across all 5 slots."""
    slots = ["breakfast", "post_breakfast", "lunch", "evening_snack", "dinner"]
    totals = {"calories": 0, "protein": 0.0, "carbs": 0.0, "fat": 0.0, "fiber": 0.0}
    for slot in slots:
        m = meal_plan.get(slot, {})
        totals["calories"] += m.get("estimated_calories", 0)
        totals["protein"] += m.get("protein_g", 0.0)
        totals["carbs"] += m.get("carbs_g", 0.0)
        totals["fat"] += m.get("fat_g", 0.0)
        totals["fiber"] += m.get("fiber_g", 0.0)
    return totals


def _format_plan_detail(meal_plan: dict) -> str:
    slots = ["breakfast", "post_breakfast", "lunch", "evening_snack", "dinner"]
    lines = []
    for slot in slots:
        m = meal_plan.get(slot, {})
        lines.append(
            f"  {slot.upper()}: {m.get('recipe_name', 'N/A')} | "
            f"{m.get('estimated_calories', 0)} kcal | "
            f"P:{m.get('protein_g', 0)}g C:{m.get('carbs_g', 0)}g F:{m.get('fat_g', 0)}g"
        )
        # Show individual courses so the LLM can reason about component balance
        for i, course in enumerate(m.get("courses", []), 1):
            lines.append(
                f"    Course {i}: {course.get('recipe_name', '?')} — "
                f"{course.get('estimated_calories', 0)} kcal | "
                f"P:{course.get('protein_g', 0)}g"
            )
    return "\n".join(lines)


def run_dietician(state: dict) -> dict:
    """
    Dietician node for LangGraph.
    Reads: meal_plan, user_profile, revision_count
    Writes: nutrition_report, is_approved, revision_count
    """
    meal_plan = state["meal_plan"]
    user_profile = state["user_profile"]
    revision_count = state.get("revision_count", 0)

    targets = user_profile.get("nutrition_targets", {})
    totals = _compute_totals(meal_plan)

    logger.info(
        f"Dietician: reviewing plan | "
        f"Calories: {totals['calories']}/{targets.get('calories', 2200)} | "
        f"Protein: {totals['protein']:.0f}/{targets.get('protein_g', 120)}g"
    )

    # Force-approve after max revisions to avoid infinite loop
    if revision_count >= MAX_REVISIONS:
        logger.warning(f"Dietician: max revisions ({MAX_REVISIONS}) reached — force-approving.")
        nutrition_report = {
            "is_approved": True,
            "issues": ["Force-approved after max revision cycles."],
            "revision_instructions": None,
            "dietician_notes": f"Plan auto-approved after {MAX_REVISIONS} revisions.",
            **_build_report_fields(totals, targets),
        }
        return {**state, "nutrition_report": nutrition_report, "is_approved": True}

    user_msg = USER_PROMPT_TEMPLATE.format(
        target_calories=targets.get("calories", 2200),
        target_protein=targets.get("protein_g", 120),
        target_carbs=targets.get("carbs_g", 250),
        target_fat=targets.get("fat_g", 70),
        target_fiber=targets.get("fiber_g", 30),
        total_calories=totals["calories"],
        total_protein=round(totals["protein"], 1),
        total_carbs=round(totals["carbs"], 1),
        total_fat=round(totals["fat"], 1),
        total_fiber=round(totals["fiber"], 1),
        meal_plan_detail=_format_plan_detail(meal_plan),
    )

    llm = _get_llm()
    messages = [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=user_msg)]

    logger.info("Dietician: calling LLM for nutritional review...")
    response = llm.invoke(messages)
    assessment = _extract_json(response.content)

    is_approved = assessment.get("approved", False)
    issues = assessment.get("issues", [])
    revision_instructions = assessment.get("revision_instructions")
    dietician_notes = assessment.get("dietician_notes", "")

    logger.info(f"Dietician verdict: {'APPROVED' if is_approved else 'REJECTED'} | Issues: {issues}")

    nutrition_report = {
        "is_approved": is_approved,
        "issues": issues,
        "revision_instructions": revision_instructions,
        "dietician_notes": dietician_notes,
        **_build_report_fields(totals, targets),
    }

    new_revision_count = revision_count if is_approved else revision_count + 1

    # If rejected, append revision instructions to state for the Brain to use
    updated_state = {
        **state,
        "nutrition_report": nutrition_report,
        "is_approved": is_approved,
        "revision_count": new_revision_count,
    }
    if not is_approved and revision_instructions:
        updated_state["revision_instructions"] = revision_instructions

    return updated_state


def _build_report_fields(totals: dict, targets: dict) -> dict:
    return {
        "total_calories": totals["calories"],
        "target_calories": targets.get("calories", 2200),
        "total_protein_g": round(totals["protein"], 1),
        "target_protein_g": targets.get("protein_g", 120),
        "total_carbs_g": round(totals["carbs"], 1),
        "target_carbs_g": targets.get("carbs_g", 250),
        "total_fat_g": round(totals["fat"], 1),
        "target_fat_g": targets.get("fat_g", 70),
        "total_fiber_g": round(totals["fiber"], 1),
    }
