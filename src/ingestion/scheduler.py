"""
src/ingestion/scheduler.py
---------------------------
Schedules daily automatic data ingestion using APScheduler.
Runs every day at 2:00 AM (configurable) and triggers the full pipeline.

Run: python -m src.ingestion.scheduler
"""

import logging
import time

import yaml
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from src.ingestion.chicago_api import ChicagoDataClient
from src.ingestion.nyc_api import NYCDataClient
from src.processing.cleaner import DataCleaner

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger(__name__)


def daily_ingestion_job(config_path: str = "config/config.yaml"):
    """Full daily ingestion job — pulls all datasets from configured cities."""
    logger.info("=" * 50)
    logger.info("Daily ingestion job started")
    logger.info("=" * 50)

    with open(config_path) as f:
        cfg = yaml.safe_load(f)

    city = cfg.get("city", "chicago")
    cleaner = DataCleaner(config_path)

    if city in ("chicago", "both"):
        try:
            client = ChicagoDataClient(config_path)
            raw    = client.fetch_all()
            cleaner.clean_crime(raw["crime"], city="chicago")
            cleaner.clean_traffic(raw["traffic"], city="chicago")
            cleaner.clean_complaints(raw["complaints"], city="chicago")
            logger.info("Chicago ingestion complete")
        except Exception as e:
            logger.error(f"Chicago ingestion failed: {e}")

    if city in ("nyc", "both"):
        try:
            nyc_client = NYCDataClient(config_path)
            nyc_raw    = nyc_client.fetch_all()
            cleaner.clean_crime(nyc_raw["crime"], city="nyc")
            cleaner.clean_traffic(nyc_raw["traffic"], city="nyc")
            cleaner.clean_complaints(nyc_raw["complaints"], city="nyc")
            logger.info("NYC ingestion complete")
        except Exception as e:
            logger.error(f"NYC ingestion failed: {e}")

    logger.info("Daily ingestion job finished")


def start_scheduler(config_path: str = "config/config.yaml"):
    with open(config_path) as f:
        cfg = yaml.safe_load(f)

    sched_cfg = cfg.get("scheduler", {})
    hour      = sched_cfg.get("run_hour", 2)
    minute    = sched_cfg.get("run_minute", 0)
    timezone  = sched_cfg.get("timezone", "America/Chicago")

    scheduler = BlockingScheduler(timezone=timezone)
    scheduler.add_job(
        daily_ingestion_job,
        trigger=CronTrigger(hour=hour, minute=minute),
        id="daily_ingestion",
        name="CityMetrics Daily Ingestion",
        replace_existing=True,
    )

    logger.info(f"Scheduler started — daily run at {hour:02d}:{minute:02d} {timezone}")
    logger.info("Press Ctrl+C to stop.")

    try:
        scheduler.start()
    except KeyboardInterrupt:
        logger.info("Scheduler stopped.")
        scheduler.shutdown()


if __name__ == "__main__":
    start_scheduler()
