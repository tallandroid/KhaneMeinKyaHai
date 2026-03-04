"""
main.py — entry point for KhaneMeinKyaHai.

Delegates to run_agent.py (single run) or scheduler.py (daily cron).
The old FastAPI REST layer has been replaced by the multi-agent pipeline.
"""

from run_agent import main

if __name__ == "__main__":
    main()
