"""
Orchestrator — LangGraph state machine that wires Brain → Dietician → Publicist.

State flow:
  START
    │
    ▼
  data_fetch          ← fetch profile, past meals, candidate recipes
    │                    (uses slot failure history to boost weak slots)
    ▼
  brain               ← generate initial meal plan (or targeted slot revision)
    │
    ▼
  dietician           ← validate nutrition (math-first fast path, LLM for borderline)
    │
    ├── approved? ──► publicist ──► memory_save ──► END
    │
    └── rejected? (revision_count < MAX) ──► brain (targeted slot re-generation)

Optimizations in this orchestrator:
  - DailyPlanState carries failed_slots so Brain can do targeted slot-level
    regeneration instead of full plan re-generation on revision rounds.
  - data_fetch_node reads slot failure history to boost candidate pool for
    slots that have historically underperformed nutritional validation.
  - memory_save_node persists revision_count and failed_slots for learning.
"""

import logging
from datetime import datetime
from typing import Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from agents.brain import run_brain
from agents.data_module import (
    fetch_candidate_recipes,
    format_candidates_for_prompt,
    format_past_meals_for_prompt,
    get_past_meals,
    get_recently_used_recipes,
    get_slot_failure_history,
    get_user_profile,
    save_meal_plan,
)
from agents.dietician import MAX_REVISIONS, run_dietician
from agents.publicist import run_publicist

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# State schema
# ─────────────────────────────────────────────────────────────────────────────

class DailyPlanState(TypedDict):
    date: str
    user_profile: dict
    past_meals: list
    past_meals_text: str
    candidates: dict
    candidates_text: str
    meal_plan: Optional[dict]
    nutrition_report: Optional[dict]
    is_approved: bool
    revision_count: int
    revision_instructions: Optional[str]
    # Structured slot-level revision: list of slot names that failed Dietician validation.
    # Enables Brain to do targeted slot regeneration instead of full plan re-generation.
    failed_slots: Optional[list]
    published_message: Optional[str]
    error: Optional[str]


# ─────────────────────────────────────────────────────────────────────────────
# Node functions
# ─────────────────────────────────────────────────────────────────────────────

def data_fetch_node(state: DailyPlanState) -> DailyPlanState:
    """
    Fetch all data needed before calling the Brain.
    Reads slot failure history to boost candidate count for chronically-failing slots.
    """
    logger.info("Orchestrator: fetching data...")

    user_profile = get_user_profile()
    past_meals = get_past_meals(days=7)
    recently_used = get_recently_used_recipes(days=3)

    # Read slot failure history from last 7 days to guide candidate expansion
    failure_history = get_slot_failure_history(days=7)
    if any(v > 0 for v in failure_history.values()):
        logger.info(f"Slot failure history (last 7d): {failure_history}")

    candidates = fetch_candidate_recipes(
        user_profile=user_profile,
        avoid_recipes=recently_used,
        candidates_per_slot=8,
        failure_history=failure_history,
    )

    past_meals_text = format_past_meals_for_prompt(past_meals)
    candidates_text = format_candidates_for_prompt(candidates)

    logger.info(
        f"Data fetch complete — {sum(len(v) for v in candidates.values())} candidate recipes loaded."
    )

    return {
        **state,
        "user_profile": user_profile,
        "past_meals": past_meals,
        "past_meals_text": past_meals_text,
        "candidates": candidates,
        "candidates_text": candidates_text,
    }


def brain_node(state: DailyPlanState) -> DailyPlanState:
    """
    Brain node — generates full plan on first run, targeted slot revision on retries.

    When failed_slots is set (from Dietician), Brain only regenerates those slots
    and merges them back into the existing meal_plan, saving ~60% LLM tokens.
    """
    failed_slots = state.get("failed_slots") or []

    if state.get("revision_instructions"):
        if failed_slots:
            logger.info(
                f"Brain: targeted revision round {state['revision_count']} "
                f"— fixing slots: {failed_slots}"
            )
        else:
            logger.info(
                f"Brain: full revision round {state['revision_count']} "
                "— applying Dietician feedback."
            )
        # For full revision (no failed_slots), append feedback to candidates text
        if not failed_slots:
            revision_note = (
                f"\n\n⚠️ DIETICIAN FEEDBACK (MUST ADDRESS):\n{state['revision_instructions']}"
            )
            state = {**state, "candidates_text": state["candidates_text"] + revision_note}

    return run_brain(state)


def dietician_node(state: DailyPlanState) -> DailyPlanState:
    return run_dietician(state)


def publicist_node(state: DailyPlanState) -> DailyPlanState:
    return run_publicist(state)


def memory_save_node(state: DailyPlanState) -> DailyPlanState:
    """Persist today's approved plan to agentic memory, including failure metadata."""
    logger.info("Orchestrator: saving meal plan to memory...")
    save_meal_plan(
        date=state["date"],
        plan=state["meal_plan"],
        nutrition_report=state.get("nutrition_report"),
        revision_count=state.get("revision_count", 0),
        failed_slots=state.get("failed_slots") or [],
    )
    return state


# ─────────────────────────────────────────────────────────────────────────────
# Routing logic
# ─────────────────────────────────────────────────────────────────────────────

def route_after_dietician(state: DailyPlanState) -> str:
    """Conditional edge: approved → publicist; rejected → brain (if retries left)."""
    if state.get("is_approved"):
        logger.info("Dietician approved the plan → proceeding to Publicist.")
        return "publicist"
    if state.get("revision_count", 0) >= MAX_REVISIONS:
        logger.warning("Max revisions reached → force-publishing anyway.")
        return "publicist"
    failed = state.get("failed_slots") or []
    if failed:
        logger.info(
            f"Dietician rejected (revision {state['revision_count']}) — "
            f"targeted fix for slots: {failed}"
        )
    else:
        logger.info(f"Dietician rejected (revision {state['revision_count']}) → sending back to Brain.")
    return "brain"


# ─────────────────────────────────────────────────────────────────────────────
# Graph construction
# ─────────────────────────────────────────────────────────────────────────────

def build_graph() -> StateGraph:
    graph = StateGraph(DailyPlanState)

    graph.add_node("data_fetch", data_fetch_node)
    graph.add_node("brain", brain_node)
    graph.add_node("dietician", dietician_node)
    graph.add_node("publicist", publicist_node)
    graph.add_node("memory_save", memory_save_node)

    graph.add_edge(START, "data_fetch")
    graph.add_edge("data_fetch", "brain")
    graph.add_edge("brain", "dietician")
    graph.add_conditional_edges(
        "dietician",
        route_after_dietician,
        {"publicist": "publicist", "brain": "brain"},
    )
    graph.add_edge("publicist", "memory_save")
    graph.add_edge("memory_save", END)

    return graph


def run_pipeline(date: str | None = None) -> dict:
    """
    Entry point — compile graph and run the full daily recommendation pipeline.
    Returns the final state.
    """
    run_date = date or datetime.today().strftime("%Y-%m-%d")
    logger.info(f"Starting KhaneMeinKyaHai pipeline for {run_date}")

    graph = build_graph()
    compiled = graph.compile()

    initial_state: DailyPlanState = {
        "date": run_date,
        "user_profile": {},
        "past_meals": [],
        "past_meals_text": "",
        "candidates": {},
        "candidates_text": "",
        "meal_plan": None,
        "nutrition_report": None,
        "is_approved": False,
        "revision_count": 0,
        "revision_instructions": None,
        "failed_slots": None,
        "published_message": None,
        "error": None,
    }

    final_state = compiled.invoke(initial_state)
    logger.info("Pipeline completed successfully.")
    return final_state
