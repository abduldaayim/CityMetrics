"""
src/analytics/traffic_analyzer.py
-----------------------------------
Analyses traffic congestion patterns from speed sensor data.
Produces:
  - Congestion score per street segment
  - Peak-hour vs off-peak comparison
  - Time-of-day congestion matrix (for Tableau hour slider)
  - Top bottleneck street segments
"""

import logging
from typing import Dict, List

import numpy as np
import pandas as pd
import yaml

logger = logging.getLogger(__name__)


class TrafficAnalyzer:
    """
    Computes congestion metrics from cleaned traffic speed data.
    All outputs are shaped for direct Tableau import.
    """

    def __init__(self, config_path: str = "config/config.yaml"):
        with open(config_path) as f:
            cfg = yaml.safe_load(f)
        traffic_cfg          = cfg["traffic"]
        self.threshold       = traffic_cfg["congestion_threshold"]
        self.peak_morning    = traffic_cfg["peak_hours"]["morning"]
        self.peak_evening    = traffic_cfg["peak_hours"]["evening"]

    # ── Congestion scoring ────────────────────────────────────────────────────

    def segment_congestion_scores(self, traffic_df: pd.DataFrame) -> pd.DataFrame:
        """
        Compute a congestion score per street segment.

        Score = 1 - mean(congestion_ratio)
        Higher score = more congested segment.
        """
        logger.info("Computing per-segment congestion scores ...")

        id_col = "segmentid" if "segmentid" in traffic_df.columns else "id"

        if traffic_df.empty or id_col not in traffic_df.columns:
            logger.warning("No segment ID column found")
            return pd.DataFrame()

        agg = traffic_df.groupby(id_col).agg(
            mean_speed=("speed", "mean"),
            min_speed=("speed", "min"),
            speed_std=("speed", "std"),
            congestion_ratio=("congestion_ratio", "mean"),
            pct_congested=("is_congested", "mean"),
            obs_count=("speed", "count"),
        ).reset_index()

        # Congestion score: higher = worse traffic
        agg["congestion_score"] = (1 - agg["congestion_ratio"]).clip(0, 1).round(4)

        # Add street name if available
        if "street" in traffic_df.columns:
            street_names = (
                traffic_df.groupby(id_col)["street"]
                .first()
                .reset_index()
            )
            agg = agg.merge(street_names, on=id_col, how="left")

        agg = agg.sort_values("congestion_score", ascending=False)
        agg["bottleneck_rank"] = range(1, len(agg) + 1)

        logger.info(
            f"Scored {len(agg):,} segments | "
            f"Mean congestion: {agg['congestion_score'].mean():.3f}"
        )
        return agg.reset_index(drop=True)

    # ── Time-of-day matrix ────────────────────────────────────────────────────

    def hourly_congestion_matrix(self, traffic_df: pd.DataFrame) -> pd.DataFrame:
        """
        Build a city-wide congestion score for each hour of the day (0–23).
        Output: DataFrame with columns [hour, mean_congestion_score, pct_congested]
        Perfect for Tableau hour-of-day slider.
        """
        logger.info("Building hourly congestion matrix ...")

        if traffic_df.empty or "hour" not in traffic_df.columns:
            logger.warning("No traffic data — skipping hourly matrix")
            return pd.DataFrame()

        matrix = (
            traffic_df.groupby("hour")
            .agg(
                mean_congestion_score=("congestion_ratio", lambda x: (1 - x.mean()).round(4)),
                pct_congested=("is_congested", "mean"),
                obs_count=("speed", "count"),
            )
            .reset_index()
        )

        # Label peak hours
        matrix["period"] = matrix["hour"].apply(
            lambda h: "Morning Peak" if h in self.peak_morning
            else ("Evening Peak" if h in self.peak_evening
            else ("Night" if h < 6 or h >= 22 else "Off-Peak"))
        )

        logger.info(f"Hourly matrix: {len(matrix)} hour slots")
        return matrix

    # ── Peak vs off-peak ──────────────────────────────────────────────────────

    def peak_vs_offpeak(self, traffic_df: pd.DataFrame) -> Dict:
        """
        Compare congestion during peak and off-peak hours.
        Returns a summary dict ready for reporting.
        """
        if traffic_df.empty or "hour" not in traffic_df.columns:
            return {}

        all_peak = self.peak_morning + self.peak_evening

        peak_df    = traffic_df[traffic_df["hour"].isin(all_peak)]
        offpeak_df = traffic_df[~traffic_df["hour"].isin(all_peak)]

        def _stats(df):
            if df.empty:
                return {"mean_speed": 0, "pct_congested": 0}
            return {
                "mean_speed":      round(df["speed"].mean(), 1),
                "pct_congested":   round(df["is_congested"].mean() * 100, 1),
                "congestion_score": round((1 - df["congestion_ratio"].mean()), 3),
            }

        result = {
            "morning_peak": _stats(traffic_df[traffic_df["hour"].isin(self.peak_morning)]),
            "evening_peak": _stats(traffic_df[traffic_df["hour"].isin(self.peak_evening)]),
            "all_peak":     _stats(peak_df),
            "off_peak":     _stats(offpeak_df),
        }

        if result["all_peak"]["mean_speed"] > 0:
            ratio = result["all_peak"]["mean_speed"] / max(result["off_peak"]["mean_speed"], 1)
            result["peak_slowdown_pct"] = round((1 - ratio) * 100, 1)

        logger.info(
            f"Peak congestion: {result['all_peak'].get('pct_congested', 0):.1f}% | "
            f"Off-peak: {result['off_peak'].get('pct_congested', 0):.1f}%"
        )
        return result

    # ── Top bottlenecks ───────────────────────────────────────────────────────

    def top_bottlenecks(
        self, segment_scores: pd.DataFrame, n: int = 20
    ) -> pd.DataFrame:
        """Return the N most congested street segments."""
        return segment_scores.head(n)
