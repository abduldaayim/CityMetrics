"""
src/ingestion/chicago_api.py
-----------------------------
Client for the Chicago Data Portal (Socrata API).
Pulls crime, traffic, 311 complaints and building permits.
All datasets use the Socrata Open Data API (SODA) format.

Docs: https://dev.socrata.com/foundry/data.cityofchicago.org
"""

import logging
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import pandas as pd
import requests
import yaml
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)


class ChicagoDataClient:
    """
    Socrata API client for the Chicago Data Portal.
    Handles pagination, rate limiting, and raw file caching.
    """

    def __init__(self, config_path: str = "config/config.yaml"):
        with open(config_path) as f:
            cfg = yaml.safe_load(f)
        self.cfg         = cfg["chicago"]
        self.paths       = cfg["paths"]
        self.base_url    = self.cfg["base_url"]
        self.app_token   = os.getenv("CHICAGO_APP_TOKEN", self.cfg.get("app_token", ""))
        self.default_limit = self.cfg["default_limit"]
        self.days_back   = self.cfg["days_back"]

        self.session = requests.Session()
        if self.app_token:
            self.session.headers.update({"X-App-Token": self.app_token})

    # ── Core fetcher ──────────────────────────────────────────────────────────

    def _fetch(
        self,
        dataset_id: str,
        params: dict,
        limit: Optional[int] = None,
    ) -> pd.DataFrame:
        """
        Paginate through a Socrata dataset and return a DataFrame.
        Handles 429 rate-limit responses with automatic retry.
        """
        url = f"{self.base_url}/{dataset_id}.json"
        limit = limit or self.default_limit
        offset = 0
        all_records = []

        params.update({"$limit": min(limit, 50_000), "$offset": offset})

        while True:
            params["$offset"] = offset
            try:
                resp = self.session.get(url, params=params, timeout=30)
                resp.raise_for_status()
            except requests.HTTPError as e:
                if resp.status_code == 429:
                    import time
                    logger.warning("Rate limited — waiting 10s ...")
                    time.sleep(10)
                    continue
                raise

            batch = resp.json()
            if not batch:
                break

            all_records.extend(batch)
            logger.info(f"  Fetched {len(all_records):,} records so far ...")

            if len(batch) < params["$limit"] or len(all_records) >= limit:
                break
            offset += params["$limit"]

        df = pd.DataFrame(all_records)
        logger.info(f"Total fetched: {len(df):,} records from {dataset_id}")
        return df

    # ── Dataset-specific methods ───────────────────────────────────────────────

    def fetch_crime(self, days_back: Optional[int] = None) -> pd.DataFrame:
        """
        Pull recent crime incidents.
        Key fields: date, primary_type, description, latitude, longitude,
                    community_area, arrest, domestic
        """
        days_back = days_back or self.days_back
        since = (datetime.now() - timedelta(days=days_back)).strftime("%Y-%m-%dT00:00:00")

        logger.info(f"Fetching Chicago crime data (last {days_back} days) ...")
        params = {
            "$where": f"date >= '{since}'",
            "$select": (
                "id,date,primary_type,description,location_description,"
                "arrest,domestic,community_area,latitude,longitude,year"
            ),
            "$order": "date DESC",
        }
        df = self._fetch(self.cfg["datasets"]["crime"], params)
        return self._save_raw(df, "chicago_crime")

    def fetch_traffic(self) -> pd.DataFrame:
        """
        Pull traffic congestion estimates by street segment.
        Key fields: segmentid, street, speed, bus_count, time
        """
        logger.info("Fetching Chicago traffic speed data ...")
        params = {
            "$select": "segmentid,street,direction,from_street,to_street,speed,bus_count,_traffic",
            "$limit": 10_000,
        }
        df = self._fetch(self.cfg["datasets"]["traffic"], params)
        return self._save_raw(df, "chicago_traffic")

    def fetch_311_complaints(self, days_back: Optional[int] = None) -> pd.DataFrame:
        """
        Pull 311 service requests (infrastructure complaints).
        Key fields: sr_number, sr_type, status, created_date,
                    closed_date, latitude, longitude, community_area
        """
        days_back = days_back or self.days_back
        since = (datetime.now() - timedelta(days=days_back)).strftime("%Y-%m-%dT00:00:00")

        logger.info(f"Fetching Chicago 311 complaints (last {days_back} days) ...")
        params = {
            "$where":  f"created_date >= '{since}'",
            "$select": (
                "sr_number,sr_type,sr_short_code,status,origin,"
                "created_date,closed_date,community_area,latitude,longitude"
            ),
            "$order":  "created_date DESC",
        }
        df = self._fetch(self.cfg["datasets"]["complaints"], params)
        return self._save_raw(df, "chicago_311")

    def fetch_building_permits(self, days_back: Optional[int] = None) -> pd.DataFrame:
        """
        Pull building permits as an economic activity proxy.
        """
        days_back = days_back or self.days_back
        since = (datetime.now() - timedelta(days=days_back)).strftime("%Y-%m-%dT00:00:00")

        logger.info(f"Fetching Chicago building permits (last {days_back} days) ...")
        params = {
            "$where":  f"issue_date >= '{since}'",
            "$select": (
                "id,permit_type,permit_status,issue_date,estimated_cost,"
                "community_area,latitude,longitude"
            ),
            "$order":  "issue_date DESC",
        }
        df = self._fetch(self.cfg["datasets"]["permits"], params)
        return self._save_raw(df, "chicago_permits")

    # ── Persistence ───────────────────────────────────────────────────────────

    def _save_raw(self, df: pd.DataFrame, name: str) -> pd.DataFrame:
        out_dir = Path(self.paths["raw_data"])
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{name}_{datetime.now().strftime('%Y%m%d')}.csv"
        df.to_csv(path, index=False)
        logger.info(f"Raw data saved → {path}")
        return df

    def fetch_all(self) -> dict[str, pd.DataFrame]:
        """Convenience method — fetch all datasets in one call."""
        return {
            "crime":    self.fetch_crime(),
            "traffic":  self.fetch_traffic(),
            "complaints": self.fetch_311_complaints(),
            "permits":  self.fetch_building_permits(),
        }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    client = ChicagoDataClient()
    data = client.fetch_all()
    for name, df in data.items():
        print(f"{name}: {len(df):,} rows, {list(df.columns)}")
