"""
scheduler.py — APScheduler-based daily trigger for the meal planning pipeline.

Runs the full multi-agent pipeline at a configurable time each day.

Usage:
  python scheduler.py                  # Start scheduler (blocking)
  python scheduler.py --time 07:00     # Run daily at 7:00 AM IST
  python scheduler.py --run-now        # Trigger immediately + schedule

Environment:
  SCHEDULE_TIME     — HH:MM in 24h format (default: 07:00)
  SCHEDULE_TIMEZONE — timezone string (default: Asia/Kolkata)
"""

import argparse
import logging
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)s | %(levelname)s | %(message)s",
    datefmt="%H:%M:%S",
)

logger = logging.getLogger("scheduler")


def trigger_pipeline():
    """Called by APScheduler at the scheduled time."""
    from datetime import datetime

    run_date = datetime.today().strftime("%Y-%m-%d")
    logger.info(f"Scheduler triggered — running pipeline for {run_date}")

    try:
        from agents.orchestrator import run_pipeline
        run_pipeline(date=run_date)
        logger.info("Scheduled pipeline run complete.")
    except Exception as exc:
        logger.exception(f"Scheduled pipeline run failed: {exc}")


def parse_args():
    parser = argparse.ArgumentParser(description="KhaneMeinKyaHai scheduler")
    parser.add_argument(
        "--time",
        type=str,
        default=None,
        help="Daily run time as HH:MM (default: 07:00 or SCHEDULE_TIME env var)",
    )
    parser.add_argument(
        "--timezone",
        type=str,
        default=None,
        help="Timezone (default: Asia/Kolkata or SCHEDULE_TIMEZONE env var)",
    )
    parser.add_argument(
        "--run-now",
        action="store_true",
        help="Trigger pipeline immediately before starting the scheduler",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    schedule_time = args.time or os.getenv("SCHEDULE_TIME", "07:00")
    timezone = args.timezone or os.getenv("SCHEDULE_TIMEZONE", "Asia/Kolkata")

    hour, minute = map(int, schedule_time.split(":"))

    try:
        from apscheduler.schedulers.blocking import BlockingScheduler
        from apscheduler.triggers.cron import CronTrigger
    except ImportError:
        logger.error("apscheduler not installed. Run: pip install apscheduler")
        sys.exit(1)

    if args.run_now:
        logger.info("--run-now flag set — triggering pipeline immediately...")
        trigger_pipeline()

    scheduler = BlockingScheduler(timezone=timezone)
    scheduler.add_job(
        trigger_pipeline,
        CronTrigger(hour=hour, minute=minute, timezone=timezone),
        id="daily_meal_plan",
        name="Daily Meal Plan Generation",
        replace_existing=True,
    )

    logger.info(f"Scheduler started — pipeline will run daily at {schedule_time} ({timezone})")
    logger.info("Press Ctrl+C to stop.")

    try:
        scheduler.start()
    except KeyboardInterrupt:
        logger.info("Scheduler stopped.")
        scheduler.shutdown()


if __name__ == "__main__":
    main()
