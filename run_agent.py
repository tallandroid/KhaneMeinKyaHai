"""
run_agent.py — CLI entry point for the KhaneMeinKyaHai multi-agent pipeline.

Usage:
  python run_agent.py                  # Run for today
  python run_agent.py --date 2026-03-05   # Run for a specific date
  python run_agent.py --dry-run        # Skip publishing, just print plan

Environment:
  HUGGINGFACE_API_KEY  — required for LLM
  TELEGRAM_BOT_TOKEN   — optional, enables Telegram dispatch
  TELEGRAM_CHAT_ID     — optional, Telegram target chat
"""

import argparse
import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

# Ensure project root is on sys.path
sys.path.insert(0, str(Path(__file__).parent))

from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)s | %(levelname)s | %(message)s",
    datefmt="%H:%M:%S",
)

logger = logging.getLogger("run_agent")


def parse_args():
    parser = argparse.ArgumentParser(
        description="KhaneMeinKyaHai — AI-powered daily Indian meal planner"
    )
    parser.add_argument(
        "--date",
        type=str,
        default=None,
        help="Target date in YYYY-MM-DD format (default: today)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate plan but skip publishing to channels",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable DEBUG-level logging",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    if args.dry_run:
        os.environ["DRY_RUN"] = "true"
        logger.info("DRY RUN mode — plan will be generated but not dispatched.")

    run_date = args.date or datetime.today().strftime("%Y-%m-%d")

    # Validate HuggingFace API key
    if not os.getenv("HUGGINGFACE_API_KEY"):
        logger.error("HUGGINGFACE_API_KEY is not set. Please add it to your .env file.")
        sys.exit(1)

    logger.info(f"{'='*50}")
    logger.info(f"  KhaneMeinKyaHai — Daily Meal Planner")
    logger.info(f"  Date: {run_date}")
    logger.info(f"{'='*50}")

    from agents.orchestrator import run_pipeline

    try:
        final_state = run_pipeline(date=run_date)

        # Summary output
        print("\n" + "─" * 50)
        print("PIPELINE SUMMARY")
        print("─" * 50)
        print(f"Date:          {final_state['date']}")
        print(f"Approved:      {final_state.get('is_approved', False)}")
        print(f"Revisions:     {final_state.get('revision_count', 0)}")

        nr = final_state.get("nutrition_report", {})
        if nr:
            print(f"Calories:      {nr.get('total_calories')} / {nr.get('target_calories')} kcal")
            print(f"Protein:       {nr.get('total_protein_g')}g / {nr.get('target_protein_g')}g")
        print("─" * 50)

        if final_state.get("error"):
            logger.error(f"Pipeline error: {final_state['error']}")
            sys.exit(1)

    except KeyboardInterrupt:
        logger.info("Interrupted by user.")
        sys.exit(0)
    except Exception as exc:
        logger.exception(f"Pipeline failed: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
