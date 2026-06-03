"""
src/ingestion/nyc_api.py
-------------------------
Client for NYC Open Data (Socrata API).
Pulls NYPD crime complaints, DOT traffic speeds and 311 service requests.

Docs: https://dev.socrata.com/foundry/data.cityofnewyork.us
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


class NYCDataClient:
    """
    Socrata API client for NYC Open Data.
    Mirror of ChicagoDataClient — same SODA API, different domain and dataset IDs.
    """

    def __init__(self, config_path: str = "config/config.yaml"):
        with open(config_path) as f:
            cfg = yaml.safe_load(f)
        self.cfg        = cfg["nyc"]
        self.paths      = cfg["paths"]
        self.base_url   = self.cfg["base_url"]
        self.app_token  = os.getenv("NYC_APP_TOKEN", self.cfg.get("app_token", ""))
        self.default_limit = self.cfg["default_limit"]
        self.days_back  = self.cfg["days_back"]

        self.session = requests.Session()
        if self.app_token:
            self.session.headers.update({"X-App-Token": self.app_token})

    # ── Core fetcher ──────────────────────────────────────────────────────────

    def _fetch(self, dataset_id: str, params: dict, limit: Optional[int] = None) -> pd.DataFrame:
        url    = f"{self.base_url}/{dataset_id}.json"
        limit  = limit or self.default_limit
        offset = 0
        all_records = []

        params.update({"$limit": min(limit, 50_000)})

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
            logger.info(f"  Fetched {len(all_records):,} records ...")
            if len(batch) < params["$limit"] or len(all_records) >= limit:
                break
            offset += params["$limit"]

        df = pd.DataFrame(all_records)
        logger.info(f"Total fetched: {len(df):,} records from {dataset_id}")
        return df

    # ── Dataset-specific methods ───────────────────────────────────────────────

    def fetch_crime(self, days_back: Optional[int] = None) -> pd.DataFrame:
        """
        Pull NYPD complaint data.
        Key fields: cmplnt_fr_dt, ofns_desc, boro_nm, latitude, longitude,
                    law_cat_cd (FELONY/MISDEMEANOR/VIOLATION)
        """
        days_back = days_back or self.days_back
        since = (datetime.now() - timedelta(days=days_back)).strftime("%Y-%m-%dT00:00:00")

        logger.info(f"Fetching NYC crime data (last {days_back} days) ...")
        params = {
            "$where":  f"cmplnt_fr_dt >= '{since}'",
            "$select": (
                "cmplnt_num,cmplnt_fr_dt,ofns_desc,law_cat_cd,"
                "boro_nm,addr_pct_cd,latitude,longitude"
            ),
            "$order":  "cmplnt_fr_dt DESC",
        }
        df = self._fetch(self.cfg["datasets"]["crime"], params)
        # Normalise column names to match Chicago schema
        df = df.rename(columns={
            "cmplnt_fr_dt": "date",
            "ofns_desc":    "primary_type",
            "law_cat_cd":   "description",
            "boro_nm":      "community_area",
        })
        df["city"] = "nyc"
        return self._save_raw(df, "nyc_crime")

    def fetch_traffic(self) -> pd.DataFrame:
        """
        Pull DOT real-time traffic speed data.
        Key fields: id, speed, travel_time, status, data_as_of, link_name
        """
        logger.info("Fetching NYC traffic speed data ...")
        params = {
            "$select": "id,speed,travel_time,status,data_as_of,link_name,link_points",
            "$limit":  5_000,
        }
        df = self._fetch(self.cfg["datasets"]["traffic"], params)
        df["city"] = "nyc"
        return self._save_raw(df, "nyc_traffic")

    def fetch_311_complaints(self, days_back: Optional[int] = None) -> pd.DataFrame:
        """
        Pull NYC 311 service requests.
        Key fields: unique_key, created_date, complaint_type, status,
                    borough, latitude, longitude
        """
        days_back = days_back or self.days_back
        since = (datetime.now() - timedelta(days=days_back)).strftime("%Y-%m-%dT00:00:00")

        logger.info(f"Fetching NYC 311 complaints (last {days_back} days) ...")
        params = {
            "$where":  f"created_date >= '{since}'",
            "$select": (
                "unique_key,created_date,closed_date,complaint_type,"
                "status,borough,latitude,longitude"
            ),
            "$order":  "created_date DESC",
        }
        df = self._fetch(self.cfg["datasets"]["complaints"], params)
        df["city"] = "nyc"
        return self._save_raw(df, "nyc_311")

    # ── Persistence ───────────────────────────────────────────────────────────

    def _save_raw(self, df: pd.DataFrame, name: str) -> pd.DataFrame:
        out_dir = Path(self.paths["raw_data"])
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{name}_{datetime.now().strftime('%Y%m%d')}.csv"
        df.to_csv(path, index=False)
        logger.info(f"Raw data saved → {path}")
        return df

    def fetch_all(self) -> dict[str, pd.DataFrame]:
        return {
            "crime":      self.fetch_crime(),
            "traffic":    self.fetch_traffic(),
            "complaints": self.fetch_311_complaints(),
        }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    client = NYCDataClient()
    data = client.fetch_all()
    for name, df in data.items():
        print(f"{name}: {len(df):,} rows")
