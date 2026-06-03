"""
src/processing/cleaner.py
--------------------------
Cleans raw ingested data from Chicago and NYC APIs.
Handles type coercion, null removal, coordinate validation,
date parsing and deduplication.
"""

import logging
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
import yaml

logger = logging.getLogger(__name__)

# Chicago bounding box
CHICAGO_BBOX = {"lat": (41.6, 42.1), "lng": (-87.95, -87.5)}
# NYC bounding box
NYC_BBOX     = {"lat": (40.4, 40.95), "lng": (-74.3, -73.65)}


class DataCleaner:
    """Cleans raw city data into analysis-ready DataFrames."""

    def __init__(self, config_path: str = "config/config.yaml"):
        with open(config_path) as f:
            self.config = yaml.safe_load(f)
        self.paths = self.config["paths"]

    # ── Crime ─────────────────────────────────────────────────────────────────

    def clean_crime(self, df: pd.DataFrame, city: str = "chicago") -> pd.DataFrame:
        """
        Clean crime records.
        Output columns: date, primary_type, latitude, longitude,
                        community_area, arrest, year, city
        """
        logger.info(f"Cleaning {city} crime data — {len(df):,} raw rows")
        df = df.copy()

        # Parse date
        df["date"] = pd.to_datetime(df["date"], errors="coerce", utc=True)
        df = df.dropna(subset=["date"])

        # Numeric coordinates
        df["latitude"]  = pd.to_numeric(df["latitude"],  errors="coerce")
        df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")

        # Drop rows without coordinates
        df = df.dropna(subset=["latitude", "longitude"])

        # Validate bounding box
        bbox = CHICAGO_BBOX if city == "chicago" else NYC_BBOX
        df = df[
            df["latitude"].between(*bbox["lat"]) &
            df["longitude"].between(*bbox["lng"])
        ]

        # Standardise text
        for col in ["primary_type", "description"]:
            if col in df.columns:
                df[col] = df[col].str.strip().str.upper().fillna("UNKNOWN")

        # Add city tag
        df["city"] = city

        # Extract hour for time-of-day analysis
        df["hour"] = df["date"].dt.hour
        df["day_of_week"] = df["date"].dt.day_name()

        df = df.drop_duplicates()
        logger.info(f"Cleaned crime: {len(df):,} rows remaining")
        return df.reset_index(drop=True)

    # ── Traffic ───────────────────────────────────────────────────────────────

    def clean_traffic(self, df: pd.DataFrame, city: str = "chicago") -> pd.DataFrame:
        """
        Clean traffic speed data and compute congestion ratio.
        Output adds: congestion_ratio, is_congested, hour
        """
        logger.info(f"Cleaning {city} traffic data — {len(df):,} raw rows")
        df = df.copy()

        if city == "chicago":
            df["speed"] = pd.to_numeric(df.get("speed"), errors="coerce")
            df = df.dropna(subset=["speed"])
            # Free-flow speed in Chicago ~30 mph; ratio < 0.6 = congested
            df["congestion_ratio"] = (df["speed"] / 30.0).clip(0, 1)
        else:
            df["speed"] = pd.to_numeric(df.get("speed"), errors="coerce")
            df = df.dropna(subset=["speed"])
            df["congestion_ratio"] = (df["speed"] / 35.0).clip(0, 1)

        threshold = self.config["traffic"]["congestion_threshold"]
        df["is_congested"] = df["congestion_ratio"] < threshold
        df["city"] = city

        if "data_as_of" in df.columns:
            df["data_as_of"] = pd.to_datetime(df["data_as_of"], errors="coerce", utc=True)
            df["hour"] = df["data_as_of"].dt.hour

        df = df.drop_duplicates()
        logger.info(f"Cleaned traffic: {len(df):,} rows | "
                    f"{df['is_congested'].sum():,} congested segments")
        return df.reset_index(drop=True)

    # ── 311 Complaints ────────────────────────────────────────────────────────

    def clean_complaints(self, df: pd.DataFrame, city: str = "chicago") -> pd.DataFrame:
        """
        Clean 311 service request data.
        Output adds: resolution_days, is_resolved, complaint_category_weight
        """
        logger.info(f"Cleaning {city} 311 data — {len(df):,} raw rows")
        df = df.copy()

        # Date parsing
        date_col = "created_date" if "created_date" in df.columns else "date"
        df["created_date"] = pd.to_datetime(df.get(date_col), errors="coerce", utc=True)
        df = df.dropna(subset=["created_date"])

        if "closed_date" in df.columns:
            df["closed_date"] = pd.to_datetime(df["closed_date"], errors="coerce", utc=True)
            df["resolution_days"] = (
                df["closed_date"] - df["created_date"]
            ).dt.days.clip(0, 365)
        else:
            df["resolution_days"] = np.nan

        df["is_resolved"] = df.get("status", "").str.upper().isin(["COMPLETED", "CLOSED"])

        # Coordinates
        df["latitude"]  = pd.to_numeric(df.get("latitude"),  errors="coerce")
        df["longitude"] = pd.to_numeric(df.get("longitude"), errors="coerce")
        df = df.dropna(subset=["latitude", "longitude"])

        # Assign severity weights to complaint categories
        high_priority = ["POTHOLE", "STREET LIGHT", "TREE", "RODENT", "WATER MAIN",
                         "GRAFFITI", "BUILDING", "SIDEWALK"]
        complaint_col = "sr_type" if "sr_type" in df.columns else "complaint_type"
        if complaint_col in df.columns:
            df[complaint_col] = df[complaint_col].str.upper().fillna("OTHER")
            df["complaint_category_weight"] = df[complaint_col].apply(
                lambda x: 2.0 if any(p in x for p in high_priority) else 1.0
            )

        df["city"] = city
        df = df.drop_duplicates()
        logger.info(f"Cleaned 311: {len(df):,} rows")
        return df.reset_index(drop=True)

    # ── Save ─────────────────────────────────────────────────────────────────

    def save_processed(self, df: pd.DataFrame, name: str) -> Path:
        out_dir = Path(self.paths["processed_data"])
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{name}_clean.csv"
        df.to_csv(path, index=False)
        logger.info(f"Processed data saved → {path}")
        return path
