"""
src/analytics/health_scorer.py
--------------------------------
Computes a composite Neighbourhood Health Score (0–100) for each
community area / neighbourhood using five urban dimensions:

  1. Crime Safety       (30%) — inverse normalised crime rate
  2. Transit Access     (20%) — proximity to transit (hardcoded index)
  3. Green Space        (15%) — parks coverage estimate
  4. Infrastructure     (20%) — 311 resolution rate + low complaint density
  5. Economic Activity  (15%) — permit count as economic proxy

Final score: weighted average → scaled to [0, 100]
Higher = healthier, safer, better-resourced neighbourhood.
"""

import logging
from typing import Dict, Optional

import numpy as np
import pandas as pd
import yaml

logger = logging.getLogger(__name__)


class NeighbourhoodHealthScorer:
    """
    Computes and stores composite health scores per community area.
    Designed to work with both Chicago and NYC neighbourhood geometries.
    """

    def __init__(self, config_path: str = "config/config.yaml"):
        with open(config_path) as f:
            cfg = yaml.safe_load(f)
        self.weights = cfg["health_score"]["weights"]

    # ── Sub-scores ────────────────────────────────────────────────────────────

    def _crime_safety_score(self, crime_df: pd.DataFrame) -> pd.Series:
        """
        Lower crime rate per 1,000 residents → higher score.
        Uses crime count per community area, normalised 0–1 (inverted).
        """
        if "community_area" not in crime_df.columns:
            logger.warning("No community_area column — skipping crime score")
            return pd.Series(dtype=float)

        counts = (
            crime_df.groupby("community_area")
            .size()
            .rename("crime_count")
        )
        # Normalise 0–1 then invert (fewer crimes = higher score)
        norm = (counts - counts.min()) / (counts.max() - counts.min() + 1e-6)
        return (1 - norm).rename("crime_safety_score")

    def _infrastructure_score(self, complaints_df: pd.DataFrame) -> pd.Series:
        """
        Fewer unresolved complaints + faster resolution → higher score.
        """
        if "community_area" not in complaints_df.columns:
            return pd.Series(dtype=float)

        grp = complaints_df.groupby("community_area")

        # Resolution rate
        if "is_resolved" in complaints_df.columns:
            resolution_rate = grp["is_resolved"].mean()
        else:
            resolution_rate = pd.Series(0.5, index=grp.groups.keys())

        # Complaint density (normalised, inverted)
        complaint_count = grp.size()
        density = (complaint_count - complaint_count.min()) / (
            complaint_count.max() - complaint_count.min() + 1e-6
        )
        low_complaint_score = 1 - density

        score = (resolution_rate * 0.6 + low_complaint_score * 0.4).rename("infrastructure_score")
        return score

    def _economic_activity_score(self, permits_df: Optional[pd.DataFrame]) -> pd.Series:
        """
        More building permits → higher economic activity proxy.
        """
        if permits_df is None or "community_area" not in permits_df.columns:
            return pd.Series(dtype=float)

        counts = permits_df.groupby("community_area").size()
        norm   = (counts - counts.min()) / (counts.max() - counts.min() + 1e-6)
        return norm.rename("economic_activity_score")

    def _static_transit_score(self, community_areas: pd.Index) -> pd.Series:
        """
        Placeholder transit access scores for Chicago community areas.
        In production: compute from GTFS stop proximity or census data.
        High-transit areas (Loop, Near North Side) get higher scores.
        """
        # Rough tier scores — replace with real GTFS computation
        high_transit = {"8", "32", "28", "6", "3", "24", "33", "76", "77"}
        scores = pd.Series(
            [0.85 if str(ca) in high_transit else 0.50 for ca in community_areas],
            index=community_areas,
            name="transit_score",
        )
        return scores

    def _static_green_space_score(self, community_areas: pd.Index) -> pd.Series:
        """
        Placeholder green space scores.
        In production: compute from park shapefile intersection per community area.
        """
        # Assign moderate base score; replace with real park coverage calculation
        return pd.Series(0.55, index=community_areas, name="green_space_score")

    # ── Composite score ───────────────────────────────────────────────────────

    def compute(
        self,
        crime_df: pd.DataFrame,
        complaints_df: pd.DataFrame,
        permits_df: Optional[pd.DataFrame] = None,
    ) -> pd.DataFrame:
        """
        Compute composite health score for all community areas.

        Returns a DataFrame with columns:
          community_area, crime_safety_score, transit_score,
          green_space_score, infrastructure_score, economic_activity_score,
          health_score (0–100), health_tier (A/B/C/D/F)
        """
        logger.info("Computing neighbourhood health scores ...")

        # Get all unique community areas across datasets
        areas = pd.Index(
            sorted(
                set(crime_df["community_area"].dropna().unique()) |
                set(complaints_df["community_area"].dropna().unique())
            )
        )

        # Sub-scores
        crime_score  = self._crime_safety_score(crime_df).reindex(areas).fillna(0.5)
        infra_score  = self._infrastructure_score(complaints_df).reindex(areas).fillna(0.5)
        econ_score   = self._economic_activity_score(permits_df).reindex(areas).fillna(0.5)
        transit_score = self._static_transit_score(areas)
        green_score  = self._static_green_space_score(areas)

        # Weighted composite
        composite = (
            crime_score   * self.weights["crime_safety"]   +
            transit_score * self.weights["transit_access"] +
            green_score   * self.weights["green_space"]    +
            infra_score   * self.weights["infrastructure"] +
            econ_score    * self.weights["income_proxy"]
        )

        # Scale to 0–100
        health_score = ((composite - composite.min()) /
                        (composite.max() - composite.min() + 1e-6) * 100).round(1)

        result = pd.DataFrame({
            "community_area":         areas,
            "crime_safety_score":     crime_score.values,
            "transit_score":          transit_score.values,
            "green_space_score":      green_score.values,
            "infrastructure_score":   infra_score.values,
            "economic_activity_score": econ_score.values,
            "health_score":           health_score.values,
        })

        # Tier assignment
        result["health_tier"] = pd.cut(
            result["health_score"],
            bins=[0, 20, 40, 60, 80, 100],
            labels=["F", "D", "C", "B", "A"],
            include_lowest=True,
        )

        result = result.sort_values("health_score", ascending=False).reset_index(drop=True)
        result["rank"] = result.index + 1

        logger.info(
            f"Scored {len(result)} neighbourhoods | "
            f"Top: {result.iloc[0]['community_area']} ({result.iloc[0]['health_score']}) | "
            f"Bottom: {result.iloc[-1]['community_area']} ({result.iloc[-1]['health_score']})"
        )
        return result

    def summary(self, scores_df: pd.DataFrame) -> Dict:
        """Return a quick summary dict for logging/API."""
        return {
            "total_areas":   len(scores_df),
            "mean_score":    round(scores_df["health_score"].mean(), 1),
            "max_score":     round(scores_df["health_score"].max(), 1),
            "min_score":     round(scores_df["health_score"].min(), 1),
            "tier_counts":   scores_df["health_tier"].value_counts().to_dict(),
        }
