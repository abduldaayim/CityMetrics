"""
src/analytics/infra_ranker.py
-------------------------------
Ranks city infrastructure assets (streets, lights, public spaces) by
maintenance urgency using a Random Forest classifier trained on 311 complaint data.

Priority factors:
  - complaint_count:         total open complaints for the area
  - complaint_age_days:      average age of unresolved complaints
  - repeat_complaints:       recurring issues (same type, same location)
  - neighbourhood_score:     health score of the area (lower = more urgent)
  - complaint_category_weight: severity of complaint types
"""

import logging
from pathlib import Path
from typing import Dict, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
import yaml
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder

logger = logging.getLogger(__name__)

FEATURES = [
    "complaint_count",
    "complaint_age_days",
    "repeat_complaint_rate",
    "neighbourhood_health_score",
    "complaint_category_weight_mean",
    "unresolved_rate",
]


class InfrastructureRanker:
    """
    Random Forest model that ranks neighbourhood infrastructure
    maintenance priority from 1 (most urgent) to N (least urgent).
    """

    def __init__(self, config_path: str = "config/config.yaml"):
        with open(config_path) as f:
            cfg = yaml.safe_load(f)
        infra_cfg         = cfg["infrastructure"]
        self.paths        = cfg["paths"]
        self.n_estimators = infra_cfg["n_estimators"]
        self.random_state = infra_cfg["random_state"]
        self.model: Optional[RandomForestClassifier] = None

    # ── Feature engineering ───────────────────────────────────────────────────

    def build_features(
        self,
        complaints_df: pd.DataFrame,
        health_scores_df: Optional[pd.DataFrame] = None,
    ) -> pd.DataFrame:
        """
        Aggregate complaint data to neighbourhood level and engineer features.
        Merges with health scores if provided.
        """
        logger.info("Engineering infrastructure features ...")

        if "community_area" not in complaints_df.columns:
            raise ValueError("complaints_df must have a 'community_area' column")

        df = complaints_df.copy()

        # Age of complaint in days
        if "created_date" in df.columns:
            df["created_date"] = pd.to_datetime(df["created_date"], utc=True, errors="coerce")
            now = pd.Timestamp.now(tz="UTC")
            df["complaint_age_days"] = (now - df["created_date"]).dt.days.clip(0, 1825)
        else:
            df["complaint_age_days"] = 30

        # Repeat complaint detection (same type, same area)
        if "sr_type" in df.columns or "complaint_type" in df.columns:
            type_col = "sr_type" if "sr_type" in df.columns else "complaint_type"
            df["is_repeat"] = df.duplicated(subset=["community_area", type_col], keep=False)
        else:
            df["is_repeat"] = False

        grp = df.groupby("community_area")

        features = pd.DataFrame({
            "community_area":                grp.size().rename("complaint_count").index,
            "complaint_count":               grp.size().values,
            "complaint_age_days":            grp["complaint_age_days"].mean().values,
            "repeat_complaint_rate":         grp["is_repeat"].mean().values,
            "unresolved_rate":               (
                                              grp["is_resolved"].apply(lambda x: 1 - x.mean()).values
                                              if "is_resolved" in df.columns
                                              else np.full(grp.ngroups, 0.5)
                                             ),
            "complaint_category_weight_mean":(
                                              grp["complaint_category_weight"].mean().values
                                              if "complaint_category_weight" in df.columns
                                              else np.ones(grp.ngroups)
                                             ),
        })

        # Merge health scores (lower health = higher urgency)
        if health_scores_df is not None and "health_score" in health_scores_df.columns:
            health_map = health_scores_df.set_index("community_area")["health_score"].to_dict()
            features["neighbourhood_health_score"] = features["community_area"].map(health_map).fillna(50)
        else:
            features["neighbourhood_health_score"] = 50.0

        # Composite urgency score (for label creation / ranking without ML)
        features["raw_urgency"] = (
            features["complaint_count"]               / (features["complaint_count"].max() + 1) * 0.30 +
            features["unresolved_rate"]                                                           * 0.25 +
            features["repeat_complaint_rate"]                                                     * 0.20 +
            (1 - features["neighbourhood_health_score"] / 100)                                    * 0.15 +
            (features["complaint_age_days"] / (features["complaint_age_days"].max() + 1))         * 0.10
        )

        logger.info(f"Features built for {len(features)} community areas")
        return features.reset_index(drop=True)

    # ── Rule-based ranking (no training needed) ───────────────────────────────

    def rank(
        self,
        complaints_df: pd.DataFrame,
        health_scores_df: Optional[pd.DataFrame] = None,
    ) -> pd.DataFrame:
        """
        Rank neighbourhoods by maintenance urgency.
        Uses composite rule-based scoring — no training data required.
        Returns DataFrame sorted by urgency (most urgent first).
        """
        features = self.build_features(complaints_df, health_scores_df)

        features = features.sort_values("raw_urgency", ascending=False).reset_index(drop=True)
        features["priority_rank"] = features.index + 1

        # Priority tier
        n = len(features)
        features["priority_tier"] = pd.cut(
            features["priority_rank"],
            bins=[0, n // 4, n // 2, 3 * n // 4, n],
            labels=["CRITICAL", "HIGH", "MEDIUM", "LOW"],
            include_lowest=True,
        )

        # Urgency score 0–100
        features["urgency_score"] = (
            (features["raw_urgency"] - features["raw_urgency"].min()) /
            (features["raw_urgency"].max() - features["raw_urgency"].min() + 1e-6) * 100
        ).round(1)

        logger.info(
            f"Ranked {len(features)} areas | "
            f"CRITICAL: {(features['priority_tier'] == 'CRITICAL').sum()} | "
            f"HIGH: {(features['priority_tier'] == 'HIGH').sum()}"
        )
        return features[[
            "community_area", "priority_rank", "priority_tier",
            "urgency_score", "complaint_count", "unresolved_rate",
            "repeat_complaint_rate", "complaint_age_days",
            "neighbourhood_health_score",
        ]]

    def top_priorities(self, ranked_df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
        """Return the N most urgent maintenance areas."""
        return ranked_df.head(n)

    def summary(self, ranked_df: pd.DataFrame) -> Dict:
        return {
            "total_areas":    len(ranked_df),
            "critical_count": int((ranked_df["priority_tier"] == "CRITICAL").sum()),
            "high_count":     int((ranked_df["priority_tier"] == "HIGH").sum()),
            "mean_urgency":   round(ranked_df["urgency_score"].mean(), 1),
        }
