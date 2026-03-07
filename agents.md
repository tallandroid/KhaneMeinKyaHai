# KhaneMeinKyaHai — Agent Architecture

## Overview

KhaneMeinKyaHai is a multi-agent meal planning system built with LangGraph. Four specialised agents collaborate in a directed state machine to produce, validate, and deliver a personalised Indian daily meal plan.

```
START
  │
  ▼
data_fetch_node       ← loads profile, past meals, candidate recipes
  │                     (uses slot failure history to boost weak slots)
  ▼
brain_node            ← generates full 5-slot plan (or targeted slot revision)
  │
  ▼
dietician_node        ← validates nutrition (math-first fast path)
  │
  ├─ approved ──────► publicist_node  ──► memory_save_node ──► END
  │                   (inline Telegram buttons for user feedback)
  │
  └─ rejected ──────► brain_node      (up to MAX_REVISIONS=2)
                       (targeted: only re-generates failed_slots)
```

---

## Agents

### 1. Data Fetch (`agents/data_module.py`)

**Role:** Populates the LangGraph state with everything the Brain needs.

| Input | Source |
|-------|--------|
| User profile | `data/user_profile.json` |
| Past 7 days of meals | `data/memory/meal_history.json` |
| Recipe candidates (per slot) | ChromaDB RAG → Curated → Recipe Book → Stub recipes |
| Slot failure history | `meal_history.json` → `nutrition_report.failed_slots` |
| Recipe affinity scores | Supabase `recipe_ratings` table |

**Key optimizations:**
- **8 candidates per slot** (up from 4–5): gives the Brain wider choice to hit macro targets.
- **Protein-density sorting**: for `breakfast`, `lunch`, `dinner` — ranks candidates by `protein_g / 100kcal` so Brain sees high-protein options first.
- **Affinity-aware sorting**: combines protein density (60%) and Supabase affinity score (40%) for protein-critical slots; (30%/70%) for lighter slots. Recipes with affinity < 0.3 are demoted.
- **Failure-pattern expansion**: slots that have failed Dietician validation ≥3 times in the last 7 days get 3 extra candidates; ≥1 failure gets 1 extra.

---

### 2. Brain (`agents/brain.py`)

**Role:** Generates a multi-course daily meal plan across 5 slots.

| Config | Value |
|--------|-------|
| Primary LLM | `Qwen/Qwen2.5-72B-Instruct` via HuggingFace Inference API |
| Fallback LLM | `claude-opus-4-6` via Anthropic API |
| Full plan tokens | `max_new_tokens=3000`, `temperature=0.6` |
| Targeted revision tokens | `max_new_tokens=2000`, `temperature=0.5` |

**Outputs (written to state):**
- `meal_plan`: dict of 5 slots, each with `courses[]`, aggregated macros, and prep/cook times.

**Key optimizations:**

#### Targeted slot regeneration
When `failed_slots` is set in the state (populated by Dietician), Brain only re-generates those specific slots instead of the full plan:

```
Full plan (first run):     3000 tokens, all 5 slots
Targeted revision:         2000 tokens, 1-2 slots only → ~60% cheaper
```

The TARGETED_SYSTEM_PROMPT instructs the LLM to copy approved slots exactly from JSON and only fix the failing ones. After LLM response, the revised slots are merged back into the existing `meal_plan`.

#### Structured revision instructions
Revision instructions from the Dietician now include `failed_slots` as a list, enabling targeted regeneration. Free-text fallback is still supported for LLM-generated feedback.

---

### 3. Dietician (`agents/dietician.py`)

**Role:** Validates the Brain's meal plan against macro/micro targets. Approves or rejects with structured revision instructions.

| Config | Value |
|--------|-------|
| `MAX_REVISIONS` | 2 (force-approve after this) |
| LLM tokens | `max_new_tokens=1024`, `temperature=0.3` |

**Validation thresholds:**

| Macro | Threshold | Priority |
|-------|-----------|----------|
| Protein | ≥ 90% of target | CRITICAL |
| Carbs | within ±20% of target | CRITICAL |
| Calories | within ±15% of target | IMPORTANT |
| Fat | within ±30% of target | SECONDARY |

**Key optimization — Math-first fast path:**

```
               Plan macros computed
                       │
       ┌───────────────┼───────────────┐
       ▼               ▼               ▼
  Clear PASS      Borderline      Clear FAIL
 (all macros     (within 5%      (beyond threshold)
  in range)      of threshold)
       │               │               │
  Auto-approve    Call LLM       Deterministic
  (no LLM call)  (1024 tokens)  rejection + structured
                                revision_instructions
                                (no LLM call)
```

This eliminates the 1024-token LLM call in ~60% of cases (most plans either clearly pass or clearly fail).

**Structured rejection output** (written to state):
```python
{
    "is_approved": False,
    "issues": ["Protein 88g below 90% of target 120g (deficit: 32g)"],
    "failed_slots": ["lunch", "breakfast"],
    "revision_instructions": "Fix these slots: lunch, breakfast. Add high-protein courses ...",
    "dietician_notes": "..."
}
```

`failed_slots` flows into `DailyPlanState` to enable Brain's targeted slot regeneration.

---

### 4. Publicist (`agents/publicist.py`)

**Role:** Formats the validated meal plan as a rich message and dispatches it to configured channels.

**Channels (in order):**
1. Console (always — development/fallback)
2. Telegram (with inline feedback keyboard when bot token is configured)
3. WhatsApp via Twilio (stub — interface ready)
4. Gmail SMTP (ready — needs `EMAIL_SENDER` + `EMAIL_APP_PASSWORD`)

**Telegram feedback keyboard:**
```
[👍 Looks great!]  [👎 Swap a slot]
[🔄 Regenerate plan]
```
These buttons are handled by `feedback/telegram_feedback.py`.

---

## State Machine (`agents/orchestrator.py`)

### `DailyPlanState` fields

| Field | Type | Description |
|-------|------|-------------|
| `date` | `str` | ISO date (e.g. `"2026-03-07"`) |
| `user_profile` | `dict` | From `data/user_profile.json` |
| `past_meals` | `list` | Last 7 days from memory |
| `past_meals_text` | `str` | Formatted for Brain prompt |
| `candidates` | `dict` | Per-slot recipe lists |
| `candidates_text` | `str` | Formatted for Brain prompt |
| `meal_plan` | `dict \| None` | Brain output |
| `nutrition_report` | `dict \| None` | Dietician output |
| `is_approved` | `bool` | Dietician verdict |
| `revision_count` | `int` | Number of revision rounds so far |
| `revision_instructions` | `str \| None` | Dietician → Brain feedback text |
| **`failed_slots`** | `list \| None` | **NEW:** Slots that failed validation → enables targeted Brain revision |
| `published_message` | `str \| None` | Formatted message sent to channels |
| `error` | `str \| None` | Error message if pipeline fails |

---

## Feedback Loop (`feedback/`)

### Supabase Recipe Ratings (`feedback/supabase_ratings.py`)

Tracks per-recipe sentiment over time and feeds back into candidate selection.

**Supabase table:**
```sql
CREATE TABLE recipe_ratings (
    id          BIGSERIAL PRIMARY KEY,
    recipe_name TEXT        NOT NULL,
    date        DATE        NOT NULL,
    sentiment   TEXT        NOT NULL CHECK (sentiment IN ('positive', 'negative')),
    slot        TEXT,
    user_id     TEXT        DEFAULT 'user-001',
    created_at  TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_recipe_ratings_name ON recipe_ratings (recipe_name);
```

**Affinity score formula:**
```
affinity = positive_count / (positive_count + negative_count)
No history → 0.5 (neutral)
```

**Key functions:**
- `record_feedback(plan_date, overall_sentiment, slot_swaps, slot_recipes)` — bulk record for a full plan interaction
- `update_recipe_rating(recipe_name, sentiment, slot)` — single recipe signal
- `get_affinity_scores(recipe_names)` — batch fetch for candidate sorting
- `get_recipe_affinity(recipe_name)` — single recipe convenience wrapper

### Telegram Feedback Handler (`feedback/telegram_feedback.py`)

Long-polls Telegram Bot API for callback_query events from the inline keyboard.

**Interaction flow:**
```
User receives plan + inline buttons
         │
    ┌────┼─────────────────┐
    ▼    ▼                 ▼
  👍     👎 Swap a slot    🔄 New plan
  │      │                 │
Record   Send slot         Record negative
positive select keyboard   for all slots
feedback │                 │
         ▼                 Trigger full
       User picks slot     pipeline re-run
         │
         ▼
       Record negative
       for that slot
         │
         ▼
       Trigger targeted
       slot regeneration
```

**Usage alongside scheduler:**
```python
from feedback.telegram_feedback import TelegramFeedbackHandler

handler = TelegramFeedbackHandler()
handler.start()   # daemonised background thread
# ... scheduler runs ...
handler.stop()
```

**Standalone:**
```bash
python -m feedback.telegram_feedback
```

---

## Configuration

### Required
```env
HUGGINGFACE_API_KEY=...         # Primary LLM (Qwen2.5-72B)
ANTHROPIC_API_KEY=...           # Fallback LLM (claude-opus-4-6)
```

### For Telegram feedback (optional but recommended)
```env
TELEGRAM_BOT_TOKEN=...          # From @BotFather
TELEGRAM_CHAT_ID=...            # From @userinfobot
```

### For recipe affinity tracking (optional)
```env
SUPABASE_URL=https://<ref>.supabase.co
SUPABASE_ANON_KEY=<anon-public-key>
SUPABASE_USER_ID=user-001
```

---

## Optimization Summary

| Change | File(s) | Impact |
|--------|---------|--------|
| Math-first Dietician fast path | `dietician.py` | Eliminates LLM call in ~60% of cases |
| Structured `failed_slots` in state | `dietician.py`, `orchestrator.py` | Enables targeted regeneration |
| Targeted slot regeneration | `brain.py` | ~60% fewer tokens per revision round |
| Expanded candidate pool (8/slot) | `data_module.py` | More variety, fewer validation failures |
| Protein-density sorting | `data_module.py` | High-protein candidates first for critical slots |
| Supabase affinity-aware sorting | `data_module.py`, `feedback/supabase_ratings.py` | Plan quality improves over time |
| Slot failure pattern tracking | `data_module.py`, `orchestrator.py` | Auto-compensates for chronically-failing slots |
| Telegram inline feedback buttons | `telegram_publisher.py`, `publicist.py` | Closes human-in-the-loop gap |
| Feedback polling + regeneration | `feedback/telegram_feedback.py` | On-demand plan correction |

---

## Data Flow Diagram

```
user_profile.json
meal_history.json       ┐
ChromaDB (optional)     ├──► data_fetch_node
Supabase ratings        │       │
Stub/Curated recipes    ┘       │ (candidates sorted by
                                │  protein density + affinity)
                                ▼
                          brain_node ◄─────────────────────────────────────┐
                                │                                           │
                    Full plan (first run)                                   │
                    or targeted slot revision                               │
                    (if failed_slots present)                               │
                                │                                           │
                                ▼                                           │
                        dietician_node                                      │
                          │         │                                       │
               Math clear pass  Math clear fail / borderline                │
                    │                │                                      │
              auto-approve     (LLM review)                                 │
                    │                │                                      │
                    ▼                ▼                                      │
               is_approved=True  is_approved=False                          │
                    │                │                                      │
                    │          failed_slots=[...]  ─────────────────────────┘
                    │          revision_instructions=...
                    │
                    ▼
              publicist_node
              (Telegram + inline buttons)
                    │
                    ▼
           memory_save_node
           (persists failed_slots_history)
                    │
                   END

Later (async):
  Telegram callback_query
         │
   TelegramFeedbackHandler
         │
   record_feedback()  ──► Supabase recipe_ratings
         │
   run_pipeline()     ──► targeted/full regeneration
```
