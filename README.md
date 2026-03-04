# KhaneMeinKyaHai

An AI-powered daily Indian meal planner built on a **LangGraph multi-agent system**.
Every day it generates a nutritionally validated full-day meal plan and dispatches it to your messaging channel.

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│               LANGGRAPH ORCHESTRATOR                     │
│                                                          │
│  [SCHEDULER] → [BRAIN] → [DIETICIAN] → [PUBLICIST]      │
│                  │            │              │           │
│            [DATA MODULE]  [DATA MODULE]  Telegram/WA    │
└─────────────────────────────────────────────────────────┘
```

### Agents

| Agent | File | Role |
|---|---|---|
| **Brain** | `agents/brain.py` | Reasons over recipe candidates, drafts a 5-slot meal plan |
| **Dietician** | `agents/dietician.py` | Validates macros/micros; rejects and revises if targets are missed |
| **Publicist** | `agents/publicist.py` | Formats the plan and dispatches to Telegram / WhatsApp |
| **Data Module** | `agents/data_module.py` | Single interface: recipes, user profile, agentic memory |

### Flow

```
data_fetch → brain → dietician ──► publicist → memory_save
                  ↑      │
                  └──────┘  (rejected → back to brain, max 2 retries)
```

## Setup

1. Create and activate a conda environment:
   ```bash
   conda create -n khanemeinkyahai python=3.10
   conda activate khanemeinkyahai
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Configure environment variables:
   ```bash
   cp .env.example .env
   # Required: HUGGINGFACE_API_KEY
   # Optional: TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID (activates live dispatch)
   ```

## Usage

**Run once (today's meal plan):**
```bash
python run_agent.py
```

**Run for a specific date:**
```bash
python run_agent.py --date 2026-03-05
```

**Start daily scheduler (7 AM IST by default):**
```bash
python scheduler.py
```

**Trigger immediately + start scheduler:**
```bash
python scheduler.py --run-now
```

## Project Structure

```
├── agents/
│   ├── orchestrator.py   ← LangGraph graph definition
│   ├── brain.py          ← Meal plan generation agent
│   ├── dietician.py      ← Nutrition validation subagent
│   ├── publicist.py      ← Formatting and dispatch agent
│   └── data_module.py    ← Data interface (recipes, profile, memory)
├── data/
│   ├── stub_recipes.py   ← 30 non-veg Indian recipes with nutrition data
│   ├── user_profile.json ← User preferences and macro targets
│   └── memory/           ← Agentic memory (past meal history, JSON)
├── models/
│   └── meal_plan.py      ← Pydantic models: MealSlot, DailyMealPlan, NutritionReport
├── publishers/
│   ├── telegram_publisher.py  ← Telegram (live when token is set)
│   └── whatsapp_publisher.py  ← WhatsApp via Twilio (stubbed)
├── src/                  ← Legacy ChromaDB RAG services (used as data fallback)
├── run_agent.py          ← CLI entry point
├── scheduler.py          ← APScheduler daily trigger
└── main.py               ← Delegates to run_agent.py
```

## LLM

Uses **Qwen/Qwen2.5-72B-Instruct** via HuggingFace Inference API.
Set `LLM_MODEL` in `.env` to swap models.

## Publishing Channels

| Channel | Status | How to activate |
|---|---|---|
| Console | Always on | — |
| Telegram | Stubbed | Set `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` in `.env` |
| WhatsApp | Stubbed | Set Twilio credentials in `.env` + uncomment `twilio` in `requirements.txt` |

## Data

Recipe data is stubbed (`data/stub_recipes.py`) with 30 non-vegetarian Indian recipes across all 5 meal slots. The system falls back to the ChromaDB RAG pipeline when the vector database is populated (run `python scripts/setup_database.py` first).
