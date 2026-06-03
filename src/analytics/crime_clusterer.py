"""
src/analytics/crime_clusterer.py
----------------------------------
Identifies spatial crime hotspots using DBSCAN clustering.

Why DBSCAN over K-Means?
  - Doesn't require specifying number of clusters upfront
  - Handles arbitrary cluster shapes (crime hotspots are irregular)
  - Labels noise points (isolated incidents) as -1 — they don't distort results
  - Density-based: dense areas = hotspots, sparse = background noise
"""

import logging
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
import yaml
from sklearn.cluster import DBSCAN
from sklearn.preprocessing import StandardScaler

logger = logging.getLogger(__name__)


class CrimeClustering:
    """
    DBSCAN-based spatial crime clustering.
    Produces cluster labels, centroids, member counts and risk tiers.
    """

    def __init__(self, config_path: str = "config/config.yaml"):
        with open(config_path) as f:
            cfg = yaml.safe_load(f)
        clust = cfg["clustering"]
        self.eps         = clust["dbscan_eps"]
        self.min_samples = clust["dbscan_min_samples"]
        self.crime_focus = clust.get("crime_types_focus", [])
        self.model       = None
        self.labels_     = None

    # ── Preprocessing ─────────────────────────────────────────────────────────

    def _prepare(self, crime_df: pd.DataFrame) -> pd.DataFrame:
        """Filter to focus crime types and drop rows without coordinates."""
        df = crime_df.copy()
        df = df.dropna(subset=["latitude", "longitude"])

        if self.crime_focus and "primary_type" in df.columns:
            mask = df["primary_type"].str.upper().isin(
                [c.upper() for c in self.crime_focus]
            )
            df = df[mask]
            logger.info(f"Filtered to focus crimes: {len(df):,} incidents")

        df["latitude"]  = pd.to_numeric(df["latitude"],  errors="coerce")
        df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")
        return df.dropna(subset=["latitude", "longitude"]).reset_index(drop=True)

    # ── DBSCAN ────────────────────────────────────────────────────────────────

    def fit(self, crime_df: pd.DataFrame) -> pd.DataFrame:
        """
        Run DBSCAN on crime coordinates.

        eps = 0.003 degrees ≈ 300 metres — incidents within 300m form a cluster
        min_samples = 5 — minimum 5 incidents needed to form a hotspot

        Returns crime_df with added 'cluster_id' column.
        -1 = noise (isolated incident, not part of any hotspot)
        """
        df = self._prepare(crime_df)
        if len(df) < self.min_samples:
            logger.warning(f"Only {len(df)} records — too few for clustering")
            df["cluster_id"] = -1
            return df

        coords = df[["latitude", "longitude"]].values

        logger.info(
            f"Running DBSCAN on {len(df):,} incidents "
            f"(eps={self.eps}, min_samples={self.min_samples}) ..."
        )
        self.model  = DBSCAN(eps=self.eps, min_samples=self.min_samples, n_jobs=-1)
        self.labels_ = self.model.fit_predict(coords)
        df["cluster_id"] = self.labels_

        n_clusters = len(set(self.labels_)) - (1 if -1 in self.labels_ else 0)
        n_noise    = (self.labels_ == -1).sum()
        logger.info(
            f"DBSCAN complete: {n_clusters} hotspots found | "
            f"{n_noise:,} noise points ({n_noise/len(df):.1%})"
        )
        return df

    # ── Cluster summary ───────────────────────────────────────────────────────

    def cluster_summary(self, clustered_df: pd.DataFrame) -> pd.DataFrame:
        """
        Summarise each cluster with centroid, size, dominant crime type and risk tier.
        Excludes noise (cluster_id == -1).
        """
        hotspots = clustered_df[clustered_df["cluster_id"] >= 0].copy()

        if hotspots.empty:
            logger.warning("No clusters found — returning empty summary")
            return pd.DataFrame()

        summary_rows = []
        for cid, grp in hotspots.groupby("cluster_id"):
            centroid_lat = grp["latitude"].mean()
            centroid_lng = grp["longitude"].mean()
            size         = len(grp)

            dominant_type = (
                grp["primary_type"].value_counts().index[0]
                if "primary_type" in grp.columns and not grp["primary_type"].empty
                else "UNKNOWN"
            )

            summary_rows.append({
                "cluster_id":    int(cid),
                "centroid_lat":  round(centroid_lat, 6),
                "centroid_lng":  round(centroid_lng, 6),
                "incident_count": size,
                "dominant_type": dominant_type,
                "lat_spread":    round(grp["latitude"].std(), 5),
                "lng_spread":    round(grp["longitude"].std(), 5),
            })

        summary = pd.DataFrame(summary_rows).sort_values("incident_count", ascending=False)

        # Risk tier based on incident count
        thresholds = summary["incident_count"].quantile([0.33, 0.66])
        summary["risk_tier"] = pd.cut(
            summary["incident_count"],
            bins=[0, thresholds[0.33], thresholds[0.66], summary["incident_count"].max() + 1],
            labels=["LOW", "MEDIUM", "HIGH"],
            include_lowest=True,
        )
        summary["rank"] = range(1, len(summary) + 1)

        logger.info(
            f"Cluster summary: {len(summary)} hotspots | "
            f"Largest: {summary.iloc[0]['incident_count']} incidents"
        )
        return summary.reset_index(drop=True)

    def top_hotspots(self, summary_df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
        """Return the top N highest-risk crime hotspots."""
        return summary_df.head(n)

    def stats(self, clustered_df: pd.DataFrame) -> Dict:
        """Return quick stats dict."""
        n_clusters = clustered_df[clustered_df["cluster_id"] >= 0]["cluster_id"].nunique()
        n_noise    = (clustered_df["cluster_id"] == -1).sum()
        return {
            "total_incidents":  len(clustered_df),
            "hotspot_clusters": n_clusters,
            "noise_incidents":  int(n_noise),
            "hotspot_rate":     round((len(clustered_df) - n_noise) / max(len(clustered_df), 1), 3),
        }
