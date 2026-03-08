"""
api_server.py — standalone FastAPI server for KhaneMeinKyaHai meal plan queries.

Start with:
    uvicorn api_server:app --reload --port 8000

Interactive docs:
    http://localhost:8000/docs

Endpoints:
    GET /meal-plan/slot/{slot}?user_id=user-001   — single slot for today
    GET /meal-plan/today?user_id=user-001          — full day plan
    GET /meal-plan/slots                           — list valid slot names
    GET /health                                    — liveness check
"""

import sys
from pathlib import Path

# Ensure project root is on the path so agents/data_module etc. are importable
sys.path.insert(0, str(Path(__file__).parent))

from fastapi import FastAPI
from voice.router import router as meal_plan_router

app = FastAPI(
    title="KhaneMeinKyaHai — Meal Plan API",
    description=(
        "Query today's AI-generated Indian meal plan by slot. "
        "Returns recipe details and a `spoken_summary` field ready for any voice interface."
    ),
    version="1.0.0",
)

app.include_router(meal_plan_router)


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok"}
