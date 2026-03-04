"""
Orchestrator — LangGraph state machine that wires Brain → Dietician → Publicist.

State flow:
  START
    │
    ▼
  data_fetch          ← fetch profile, past meals, candidate recipes
    │
    ▼
  brain               ← generate initial meal plan
    │
    ▼
  dietician           ← validate nutrition
    │
    ├── approved? ──► publicist ──► memory_save ──► END
    │
    └── rejected? (revision_count < MAX) ──► brain (with revision instructions)
"""

import logging
from datetime import datetime
from typing import Annotated, Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from agents.brain import run_brain
from agents.data_module import (
    fetch_candidate_recipes,
    format_candidates_for_prompt,
    format_past_meals_for_prompt,
    get_past_meals,
    get_recently_used_recipes,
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
    published_message: Optional[str]
    error: Optional[str]


# ─────────────────────────────────────────────────────────────────────────────
# Node functions
# ─────────────────────────────────────────────────────────────────────────────

def data_fetch_node(state: DailyPlanState) -> DailyPlanState:
    """Fetch all data needed before calling the Brain."""
    logger.info("Orchestrator: fetching data...")

    user_profile = get_user_profile()
    past_meals = get_past_meals(days=7)
    recently_used = get_recently_used_recipes(days=3)

    candidates = fetch_candidate_recipes(
        user_profile=user_profile,
        avoid_recipes=recently_used,
        candidates_per_slot=5,
    )

    past_meals_text = format_past_meals_for_prompt(past_meals)
    candidates_text = format_candidates_for_prompt(candidates)

    logger.info(f"Data fetch complete — {sum(len(v) for v in candidates.values())} candidate recipes loaded.")

    return {
        **state,
        "user_profile": user_profile,
        "past_meals": past_meals,
        "past_meals_text": past_meals_text,
        "candidates": candidates,
        "candidates_text": candidates_text,
    }


def brain_node(state: DailyPlanState) -> DailyPlanState:
    """Brain node — may receive revision_instructions from Dietician on retry."""
    if state.get("revision_instructions"):
        logger.info(f"Brain: revision round {state['revision_count']} — applying Dietician feedback.")
        # Inject revision instructions into the candidates text so Brain can re-plan
        revision_note = f"\n\n⚠️ DIETICIAN FEEDBACK (MUST ADDRESS):\n{state['revision_instructions']}"
        updated_state = {**state, "candidates_text": state["candidates_text"] + revision_note}
    else:
        updated_state = state

    return run_brain(updated_state)


def dietician_node(state: DailyPlanState) -> DailyPlanState:
    return run_dietician(state)


def publicist_node(state: DailyPlanState) -> DailyPlanState:
    return run_publicist(state)


def memory_save_node(state: DailyPlanState) -> DailyPlanState:
    """Persist today's approved plan to agentic memory."""
    logger.info("Orchestrator: saving meal plan to memory...")
    save_meal_plan(
        date=state["date"],
        plan=state["meal_plan"],
        nutrition_report=state.get("nutrition_report"),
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
        "published_message": None,
        "error": None,
    }

    final_state = compiled.invoke(initial_state)
    logger.info("Pipeline completed successfully.")
    return final_state
