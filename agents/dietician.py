"""
The Dietician — expert nutritionist subagent.

Receives the Brain's meal plan, validates it against the user's macro/micronutrient
targets, and either APPROVES it or REJECTS it with specific revision instructions
sent back to the Brain.

Optimizations:
- Math-first pre-validation: clear pass/fail cases bypass the LLM entirely.
- Structured revision instructions: includes failed_slots list so Brain can
  do targeted slot-level regeneration instead of full plan re-generation.
- Borderline cases (within 5% of threshold) still use LLM for nuanced feedback.

Max 2 revision cycles before force-approving (to avoid infinite loops).
"""

import json
import logging
import re

from langchain_core.messages import HumanMessage, SystemMessage

from agents.llm_client import chat as llm_chat

logger = logging.getLogger(__name__)

MAX_REVISIONS = 2

_MEAL_TYPES = ["breakfast", "post_breakfast", "lunch", "evening_snack", "dinner"]

# Protein contribution target per slot (% of daily) — used to identify weakest slots
_SLOT_PROTEIN_SHARE = {
    "breakfast": 0.20,
    "post_breakfast": 0.08,
    "lunch": 0.30,
    "evening_snack": 0.08,
    "dinner": 0.28,
}

SYSTEM_PROMPT = """You are The Dietician — a certified nutritionist specialising in Indian non-vegetarian diets.

Your job is to review a proposed daily meal plan and validate it against the user's macro targets.

VALIDATION CHECKLIST (in priority order):
1. [CRITICAL] Protein ≥ 90% of target — muscle preservation/growth. Reject if missed.
2. [CRITICAL] Carbs within ±20% of target — primary energy source. Reject if missed.
3. [IMPORTANT] Total calories within ±15% of target.
4. [SECONDARY] Fat within ±30% of target — more lenient, fat is a secondary concern.
5. No meal slot is nutritionally empty or inappropriate for the time of day.
6. Meals are balanced across the day (not front-loaded or back-loaded excessively).

When writing revision_instructions: always specify which high-protein and/or high-carb courses to add or swap to fix deficits. Include the "failed_slots" field listing the specific meal slots that need to be fixed.

If the plan PASSES all checks, respond with:
{"approved": true, "issues": [], "failed_slots": [], "revision_instructions": null, "dietician_notes": "Brief note on the plan quality."}

If the plan FAILS, respond with:
{"approved": false, "issues": ["issue1", "issue2"], "failed_slots": ["lunch", "dinner"], "revision_instructions": "Specific instructions to the Brain on what to fix in those slots.", "dietician_notes": "Explanation."}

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


def _extract_json(text: str) -> dict:
    text = re.sub(r"```(?:json)?", "", text).strip()
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        return json.loads(match.group())
    raise ValueError(f"No JSON in dietician output:\n{text[:400]}")


def _compute_totals(meal_plan: dict) -> dict:
    """Sum macros across all 5 slots."""
    totals = {"calories": 0, "protein": 0.0, "carbs": 0.0, "fat": 0.0, "fiber": 0.0}
    for slot in _MEAL_TYPES:
        m = meal_plan.get(slot, {})
        totals["calories"] += m.get("estimated_calories", 0)
        totals["protein"] += m.get("protein_g", 0.0)
        totals["carbs"] += m.get("carbs_g", 0.0)
        totals["fat"] += m.get("fat_g", 0.0)
        totals["fiber"] += m.get("fiber_g", 0.0)
    return totals


def _format_plan_detail(meal_plan: dict) -> str:
    lines = []
    for slot in _MEAL_TYPES:
        m = meal_plan.get(slot, {})
        lines.append(
            f"  {slot.upper()}: {m.get('recipe_name', 'N/A')} | "
            f"{m.get('estimated_calories', 0)} kcal | "
            f"P:{m.get('protein_g', 0)}g C:{m.get('carbs_g', 0)}g F:{m.get('fat_g', 0)}g"
        )
        for i, course in enumerate(m.get("courses", []), 1):
            lines.append(
                f"    Course {i}: {course.get('recipe_name', '?')} — "
                f"{course.get('estimated_calories', 0)} kcal | "
                f"P:{course.get('protein_g', 0)}g"
            )
    return "\n".join(lines)


def _identify_weakest_protein_slots(meal_plan: dict, targets: dict, n: int = 2) -> list[str]:
    """Return the N slots furthest below their expected protein share."""
    target_protein = targets.get("protein_g", 120)
    deficits = []
    for slot in _MEAL_TYPES:
        actual = meal_plan.get(slot, {}).get("protein_g", 0.0)
        expected = target_protein * _SLOT_PROTEIN_SHARE.get(slot, 0.20)
        deficits.append((slot, expected - actual))
    deficits.sort(key=lambda x: x[1], reverse=True)
    return [s for s, _ in deficits[:n] if deficits[0][1] > 0]


def _fast_macro_check(
    meal_plan: dict,
    totals: dict,
    targets: dict,
) -> tuple[bool | None, list[str], list[str], str | None]:
    """
    Pure-math macro validation. No LLM call.

    Returns (passed, issues, failed_slots, revision_instructions):
      passed=True  → clear pass, auto-approve (skip LLM)
      passed=False → clear fail, return deterministic rejection (skip LLM)
      passed=None  → borderline (within 5% of threshold), delegate to LLM
    """
    target_calories = targets.get("calories", 2200)
    target_protein = targets.get("protein_g", 120)
    target_carbs = targets.get("carbs_g", 250)

    protein_ratio = totals["protein"] / target_protein if target_protein > 0 else 1.0
    carb_ratio = totals["carbs"] / target_carbs if target_carbs > 0 else 1.0
    calorie_ratio = totals["calories"] / target_calories if target_calories > 0 else 1.0

    protein_fail = protein_ratio < 0.90
    carb_low = carb_ratio < 0.80
    carb_high = carb_ratio > 1.20
    calorie_fail = not (0.85 <= calorie_ratio <= 1.15)

    # Borderline: within 5% of a critical threshold → let LLM decide
    MARGIN = 0.05
    protein_borderline = (0.90 - MARGIN) <= protein_ratio < 0.90
    carb_borderline = (
        (0.80 - MARGIN) <= carb_ratio < 0.80
        or 1.20 < carb_ratio <= (1.20 + MARGIN)
    )
    if protein_borderline or carb_borderline:
        return None, [], [], None

    issues: list[str] = []
    failed_slots: list[str] = []

    if protein_fail:
        deficit = round(target_protein - totals["protein"], 1)
        issues.append(
            f"Protein {round(totals['protein'], 1)}g is below 90% of target "
            f"{target_protein}g (deficit: {deficit}g)"
        )
        failed_slots.extend(_identify_weakest_protein_slots(meal_plan, targets, n=2))

    if carb_low:
        deficit = round(target_carbs - totals["carbs"], 1)
        issues.append(
            f"Carbs {round(totals['carbs'], 1)}g below 80% of target "
            f"{target_carbs}g (deficit: {deficit}g)"
        )
        if "lunch" not in failed_slots:
            failed_slots.append("lunch")

    elif carb_high:
        excess = round(totals["carbs"] - target_carbs, 1)
        issues.append(
            f"Carbs {round(totals['carbs'], 1)}g exceeds 120% of target "
            f"{target_carbs}g (excess: {excess}g)"
        )
        if "dinner" not in failed_slots:
            failed_slots.append("dinner")

    if calorie_fail and not protein_fail and not carb_low and not carb_high:
        issues.append(
            f"Calories {totals['calories']} kcal outside ±15% of target {target_calories} kcal"
        )

    if not issues:
        return True, [], [], None  # clear pass

    # Deduplicate while preserving order
    seen: set[str] = set()
    unique_slots: list[str] = []
    for s in failed_slots:
        if s not in seen:
            seen.add(s)
            unique_slots.append(s)
    failed_slots = unique_slots

    parts = [f"Fix these slots: {', '.join(failed_slots)}."] if failed_slots else []
    parts.append(f"Issues: {'; '.join(issues)}.")
    if protein_fail:
        parts.append(
            "Add high-protein courses (eggs, chicken, paneer, dal, fish) "
            "to the weakest slots to close the protein deficit."
        )
    if carb_low:
        parts.append(
            "Add carb-rich components (rice, roti, oats, bread, poha) "
            "to boost total carbohydrates."
        )
    if carb_high:
        parts.append("Reduce portion size of high-carb dishes or swap for lower-carb alternatives.")

    revision_instructions = " ".join(parts)
    return False, issues, failed_slots, revision_instructions


def run_dietician(state: dict) -> dict:
    """
    Dietician node for LangGraph.
    Reads:  meal_plan, user_profile, revision_count
    Writes: nutrition_report, is_approved, revision_count, failed_slots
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

    # Force-approve after max revisions
    if revision_count >= MAX_REVISIONS:
        logger.warning(f"Dietician: max revisions ({MAX_REVISIONS}) reached — force-approving.")
        nutrition_report = {
            "is_approved": True,
            "issues": ["Force-approved after max revision cycles."],
            "failed_slots": [],
            "revision_instructions": None,
            "dietician_notes": f"Plan auto-approved after {MAX_REVISIONS} revisions.",
            **_build_report_fields(totals, targets),
        }
        return {**state, "nutrition_report": nutrition_report, "is_approved": True, "failed_slots": []}

    # ── Math-first fast path ──────────────────────────────────────────────────
    fast_passed, fast_issues, fast_failed_slots, fast_revision = _fast_macro_check(
        meal_plan, totals, targets
    )

    if fast_passed is True:
        logger.info("Dietician: math check PASSED — auto-approving without LLM call.")
        nutrition_report = {
            "is_approved": True,
            "issues": [],
            "failed_slots": [],
            "revision_instructions": None,
            "dietician_notes": "All macro targets met (fast-path approval).",
            **_build_report_fields(totals, targets),
        }
        return {**state, "nutrition_report": nutrition_report, "is_approved": True, "failed_slots": []}

    if fast_passed is False:
        logger.info(f"Dietician: math check FAILED — {fast_issues} | slots: {fast_failed_slots}")
        nutrition_report = {
            "is_approved": False,
            "issues": fast_issues,
            "failed_slots": fast_failed_slots,
            "revision_instructions": fast_revision,
            "dietician_notes": "Rejected by fast math check — LLM not called.",
            **_build_report_fields(totals, targets),
        }
        return {
            **state,
            "nutrition_report": nutrition_report,
            "is_approved": False,
            "revision_count": revision_count + 1,
            "revision_instructions": fast_revision,
            "failed_slots": fast_failed_slots,
        }

    # ── Borderline: call LLM for nuanced feedback ────────────────────────────
    logger.info("Dietician: borderline macros — calling LLM for nuanced review...")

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

    messages = [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=user_msg)]
    raw_text = llm_chat(messages, max_new_tokens=1024, temperature=0.3, agent_name="dietician")
    assessment = _extract_json(raw_text)

    is_approved = assessment.get("approved", False)
    issues = assessment.get("issues", [])
    failed_slots = assessment.get("failed_slots", [])
    revision_instructions = assessment.get("revision_instructions")
    dietician_notes = assessment.get("dietician_notes", "")

    logger.info(f"Dietician verdict: {'APPROVED' if is_approved else 'REJECTED'} | Issues: {issues}")

    nutrition_report = {
        "is_approved": is_approved,
        "issues": issues,
        "failed_slots": failed_slots,
        "revision_instructions": revision_instructions,
        "dietician_notes": dietician_notes,
        **_build_report_fields(totals, targets),
    }

    new_revision_count = revision_count if is_approved else revision_count + 1

    updated_state = {
        **state,
        "nutrition_report": nutrition_report,
        "is_approved": is_approved,
        "revision_count": new_revision_count,
        "failed_slots": failed_slots if not is_approved else [],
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
