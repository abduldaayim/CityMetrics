"""
src/visualization/tableau_exporter.py
---------------------------------------
Exports all CityMetrics analytics results into Tableau-ready formats:

  1. CSV exports  — simple, works with Tableau Public and Desktop
  2. Hyper export — Tableau Data Extract for fast, offline dashboards

Each export is pre-shaped with clean column names, proper data types,
and calculated fields that Tableau can use immediately.
"""

import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional

import pandas as pd
import yaml

logger = logging.getLogger(__name__)


class TableauExporter:
    """
    Shapes and exports CityMetrics data for Tableau consumption.
    All CSVs include a 'data_date' column for Tableau date filtering.
    """

    def __init__(self, config_path: str = "config/config.yaml"):
        with open(config_path) as f:
            cfg = yaml.safe_load(f)
        self.output_dir = Path(cfg["paths"]["exports_output"])
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.today = datetime.now().strftime("%Y-%m-%d")

    # ── Health scores ─────────────────────────────────────────────────────────

    def export_health_scores(self, df: pd.DataFrame) -> Path:
        """
        Export neighbourhood health scores.
        Tableau use: choropleth map, bar chart ranking, KPI scorecard.
        """
        out = df.copy()
        out["data_date"]   = self.today
        out["score_label"] = out["health_score"].apply(
            lambda x: f"{x:.0f}/100"
        )
        # Tableau-friendly column names (no spaces, no special chars)
        out.columns = [c.lower().replace(" ", "_") for c in out.columns]

        path = self.output_dir / "health_scores.csv"
        out.to_csv(path, index=False)
        logger.info(f"Health scores exported → {path} ({len(out)} rows)")
        return path

    # ── Crime clusters ────────────────────────────────────────────────────────

    def export_crime_clusters(
        self,
        crime_df: pd.DataFrame,
        cluster_summary_df: pd.DataFrame,
    ) -> Dict[str, Path]:
        """
        Export two crime files:
          1. crime_incidents.csv  — all individual incidents (for heatmap)
          2. crime_clusters.csv   — cluster centroids (for bubble map)
        """
        paths = {}

        # Individual incidents
        incidents = crime_df[
            ["date", "primary_type", "latitude", "longitude",
             "community_area", "cluster_id"]
        ].copy()
        incidents["data_date"] = self.today
        incidents["date"]      = pd.to_datetime(incidents["date"], utc=True, errors="coerce")
        incidents["date_str"]  = incidents["date"].dt.strftime("%Y-%m-%d")
        incidents["hour"]      = incidents["date"].dt.hour

        p1 = self.output_dir / "crime_incidents.csv"
        incidents.to_csv(p1, index=False)
        paths["incidents"] = p1
        logger.info(f"Crime incidents exported → {p1} ({len(incidents)} rows)")

        # Cluster centroids
        clusters = cluster_summary_df.copy()
        clusters["data_date"] = self.today
        clusters.columns      = [c.lower().replace(" ", "_") for c in clusters.columns]

        p2 = self.output_dir / "crime_clusters.csv"
        clusters.to_csv(p2, index=False)
        paths["clusters"] = p2
        logger.info(f"Crime clusters exported → {p2} ({len(clusters)} rows)")

        return paths

    # ── Traffic ───────────────────────────────────────────────────────────────

    def export_traffic(
        self,
        segment_scores: pd.DataFrame,
        hourly_matrix: pd.DataFrame,
    ) -> Dict[str, Path]:
        """
        Export two traffic files:
          1. traffic_segments.csv — per-segment congestion score
          2. traffic_hourly.csv   — city-wide hourly congestion matrix
        """
        paths = {}

        # Segment scores
        segs = segment_scores.copy()
        segs["data_date"] = self.today
        segs.columns      = [c.lower().replace(" ", "_") for c in segs.columns]

        p1 = self.output_dir / "traffic_segments.csv"
        segs.to_csv(p1, index=False)
        paths["segments"] = p1
        logger.info(f"Traffic segments exported → {p1} ({len(segs)} rows)")

        # Hourly matrix
        hourly = hourly_matrix.copy()
        hourly["data_date"]  = self.today
        if not hourly.empty and "hour" in hourly.columns:
            hourly["hour_label"] = hourly["hour"].apply(lambda h: f"{h:02d}:00")
        p2 = self.output_dir / "traffic_hourly.csv"
        hourly.to_csv(p2, index=False)
        paths["hourly"] = p2
        logger.info(f"Traffic hourly matrix exported → {p2}")

        return paths

    # ── Infrastructure ────────────────────────────────────────────────────────

    def export_infrastructure(self, ranked_df: pd.DataFrame) -> Path:
        """
        Export infrastructure priority ranking.
        Tableau use: ranked list, bubble chart, priority map.
        """
        out = ranked_df.copy()
        out["data_date"]         = self.today
        out["urgency_score_pct"] = out["urgency_score"].apply(lambda x: f"{x:.0f}%")
        out.columns              = [c.lower().replace(" ", "_") for c in out.columns]

        path = self.output_dir / "infrastructure_priority.csv"
        out.to_csv(path, index=False)
        logger.info(f"Infrastructure priority exported → {path} ({len(out)} rows)")
        return path

    # ── Master combined export ────────────────────────────────────────────────

    def export_master(
        self,
        health_df: pd.DataFrame,
        crime_df: pd.DataFrame,
        infra_df: pd.DataFrame,
    ) -> Path:
        """
        Single combined CSV joining health, crime counts and infra urgency
        per community area. Best for a Tableau overview dashboard.
        """
        # Crime counts per area
        crime_counts = (
            crime_df.groupby("community_area")
            .size()
            .reset_index(name="crime_count_30d")
        )

        master = health_df.merge(crime_counts, on="community_area", how="left")
        master = master.merge(
            infra_df[["community_area", "urgency_score", "priority_tier",
                       "complaint_count", "unresolved_rate"]],
            on="community_area",
            how="left",
        )

        master["data_date"] = self.today
        master.columns      = [c.lower().replace(" ", "_") for c in master.columns]

        path = self.output_dir / "citymetrics_master.csv"
        master.to_csv(path, index=False)
        logger.info(f"Master export saved → {path} ({len(master)} rows)")
        return path

    # ── Export all ────────────────────────────────────────────────────────────

    def export_all(
        self,
        health_df: pd.DataFrame,
        crime_df: pd.DataFrame,
        cluster_df: pd.DataFrame,
        segment_scores: pd.DataFrame,
        hourly_matrix: pd.DataFrame,
        infra_df: pd.DataFrame,
    ) -> Dict[str, Path]:
        """Run all exports and return a dict of file paths."""
        paths = {}
        paths["health"]         = self.export_health_scores(health_df)
        paths.update(self.export_crime_clusters(crime_df, cluster_df))
        paths.update(self.export_traffic(segment_scores, hourly_matrix))
        paths["infrastructure"] = self.export_infrastructure(infra_df)
        paths["master"]         = self.export_master(health_df, crime_df, infra_df)
        logger.info(f"All exports complete → {self.output_dir}")
        return paths
