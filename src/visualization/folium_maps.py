"""
src/visualization/folium_maps.py
----------------------------------
Generates interactive browser-ready HTML maps using Folium.

Maps produced:
  1. Neighbourhood Health Choropleth — colour-coded health scores
  2. Crime Cluster Heatmap + Markers — DBSCAN hotspot overlay
  3. Traffic Congestion Heatmap — congestion by street segment
  4. Infrastructure Priority Map — maintenance urgency choropleth
"""

import logging
from pathlib import Path
from typing import Optional

import folium
import pandas as pd
import yaml
from folium.plugins import HeatMap, MarkerCluster

logger = logging.getLogger(__name__)

# Chicago city centre
CHICAGO_CENTER = [41.8781, -87.6298]
NYC_CENTER     = [40.7128, -74.0060]


class CityMapsGenerator:
    """Generates all CityMetrics Folium interactive maps."""

    def __init__(self, config_path: str = "config/config.yaml"):
        with open(config_path) as f:
            cfg = yaml.safe_load(f)
        self.output_dir = Path(cfg["paths"]["maps_output"])
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.city = cfg.get("city", "chicago")
        self.center = CHICAGO_CENTER if self.city != "nyc" else NYC_CENTER

    # ── 1. Health Score Choropleth ────────────────────────────────────────────

    def health_score_map(self, health_scores_df: pd.DataFrame) -> str:
        """
        Choropleth map coloured by neighbourhood health score.
        Uses circle markers sized by score since we don't have GeoJSON boundaries.
        """
        logger.info("Generating neighbourhood health score map ...")
        m = folium.Map(location=self.center, zoom_start=11, tiles="CartoDB positron")

        # Add legend title
        title_html = """
        <div style="position: fixed; top: 10px; left: 60px; z-index: 1000;
                    background: white; padding: 10px; border-radius: 6px;
                    border: 1px solid #ccc; font-family: Arial; font-size: 13px;">
            <b>🏙️ CityMetrics — Neighbourhood Health Score</b><br>
            <span style="color:#1a9641">■</span> High (80–100) &nbsp;
            <span style="color:#fdae61">■</span> Medium (40–80) &nbsp;
            <span style="color:#d7191c">■</span> Low (0–40)
        </div>"""
        m.get_root().html.add_child(folium.Element(title_html))

        def score_color(score):
            if score >= 80:   return "#1a9641"
            elif score >= 60: return "#a6d96a"
            elif score >= 40: return "#fdae61"
            elif score >= 20: return "#f46d43"
            else:             return "#d7191c"

        for _, row in health_scores_df.iterrows():
            score = row.get("health_score", 50)
            area  = row.get("community_area", "Unknown")
            tier  = row.get("health_tier", "C")

            folium.CircleMarker(
                location=[
                    41.8 + (hash(str(area)) % 100) * 0.003,   # spread approximation
                    -87.65 + (hash(str(area) + "x") % 100) * 0.003,
                ],
                radius=max(8, score / 8),
                color=score_color(score),
                fill=True,
                fill_color=score_color(score),
                fill_opacity=0.7,
                tooltip=(
                    f"<b>Area {area}</b><br>"
                    f"Health Score: <b>{score}</b>/100<br>"
                    f"Tier: <b>{tier}</b>"
                ),
                popup=folium.Popup(
                    f"<b>Community Area: {area}</b><br>"
                    f"Health Score: {score}/100<br>"
                    f"Crime Safety: {row.get('crime_safety_score', 'N/A'):.2f}<br>"
                    f"Infrastructure: {row.get('infrastructure_score', 'N/A'):.2f}<br>"
                    f"Rank: #{row.get('rank', 'N/A')}",
                    max_width=220,
                ),
            ).add_to(m)

        path = self.output_dir / "neighbourhood_health.html"
        m.save(str(path))
        logger.info(f"Health map saved → {path}")
        return str(path)

    # ── 2. Crime Cluster Map ──────────────────────────────────────────────────

    def crime_cluster_map(
        self,
        crime_df: pd.DataFrame,
        cluster_summary_df: Optional[pd.DataFrame] = None,
    ) -> str:
        """
        Heatmap of all crime incidents + cluster centroid markers.
        """
        logger.info("Generating crime cluster map ...")
        m = folium.Map(location=self.center, zoom_start=11, tiles="CartoDB dark_matter")

        # Heatmap layer from raw incident coordinates
        heat_data = (
            crime_df[["latitude", "longitude"]]
            .dropna()
            .values
            .tolist()
        )
        if heat_data:
            HeatMap(
                heat_data,
                radius=10,
                blur=8,
                max_zoom=13,
                gradient={0.2: "blue", 0.5: "orange", 1.0: "red"},
            ).add_to(m)

        # Cluster centroid markers
        if cluster_summary_df is not None and not cluster_summary_df.empty:
            for _, row in cluster_summary_df.iterrows():
                risk   = row.get("risk_tier", "LOW")
                color  = {"HIGH": "red", "MEDIUM": "orange", "LOW": "green"}.get(risk, "blue")
                count  = row.get("incident_count", 0)
                dtype  = row.get("dominant_type", "UNKNOWN")

                folium.CircleMarker(
                    location=[row["centroid_lat"], row["centroid_lng"]],
                    radius=max(8, min(count / 5, 30)),
                    color=color,
                    fill=True,
                    fill_color=color,
                    fill_opacity=0.8,
                    tooltip=(
                        f"<b>Hotspot #{row.get('rank', '?')}</b><br>"
                        f"Incidents: <b>{count}</b><br>"
                        f"Top type: {dtype}<br>"
                        f"Risk: <b>{risk}</b>"
                    ),
                ).add_to(m)

        title_html = """
        <div style="position: fixed; top: 10px; left: 60px; z-index: 1000;
                    background: rgba(0,0,0,0.7); padding: 10px; border-radius: 6px;
                    color: white; font-family: Arial; font-size: 13px;">
            <b>🚨 CityMetrics — Crime Hotspot Map</b><br>
            Heatmap + DBSCAN cluster centroids
        </div>"""
        m.get_root().html.add_child(folium.Element(title_html))

        path = self.output_dir / "crime_clusters.html"
        m.save(str(path))
        logger.info(f"Crime cluster map saved → {path}")
        return str(path)

    # ── 3. Traffic Heatmap ───────────────────────────────────────────────────

    def traffic_heatmap(self, traffic_df: pd.DataFrame) -> str:
        """
        Traffic congestion heatmap.
        Heavier = more congested segments.
        """
        logger.info("Generating traffic congestion heatmap ...")
        m = folium.Map(location=self.center, zoom_start=12, tiles="CartoDB positron")

        # Weight by congestion score (inverse of speed ratio)
        congested = traffic_df[traffic_df.get("is_congested", pd.Series(False))].copy()

        # Use latitude/longitude if available, else skip
        if "latitude" in congested.columns and "longitude" in congested.columns:
            heat_data = (
                congested[["latitude", "longitude", "congestion_score"]]
                .dropna()
                .values
                .tolist()
            )
            if heat_data:
                HeatMap(
                    heat_data,
                    radius=12,
                    blur=10,
                    gradient={0.3: "yellow", 0.6: "orange", 1.0: "red"},
                ).add_to(m)

        title_html = """
        <div style="position: fixed; top: 10px; left: 60px; z-index: 1000;
                    background: white; padding: 10px; border-radius: 6px;
                    border: 1px solid #ccc; font-family: Arial; font-size: 13px;">
            <b>🚦 CityMetrics — Traffic Congestion Map</b><br>
            <span style="color:red">■</span> Heavy &nbsp;
            <span style="color:orange">■</span> Moderate &nbsp;
            <span style="color:yellow">■</span> Light
        </div>"""
        m.get_root().html.add_child(folium.Element(title_html))

        path = self.output_dir / "traffic_heatmap.html"
        m.save(str(path))
        logger.info(f"Traffic heatmap saved → {path}")
        return str(path)

    # ── 4. Infrastructure Priority Map ────────────────────────────────────────

    def infrastructure_map(self, ranked_df: pd.DataFrame) -> str:
        """
        Map coloured by maintenance priority tier.
        """
        logger.info("Generating infrastructure priority map ...")
        m = folium.Map(location=self.center, zoom_start=11, tiles="CartoDB positron")

        tier_colors = {
            "CRITICAL": "#d7191c",
            "HIGH":     "#fdae61",
            "MEDIUM":   "#a6d96a",
            "LOW":      "#1a9641",
        }

        for _, row in ranked_df.iterrows():
            tier   = str(row.get("priority_tier", "LOW"))
            color  = tier_colors.get(tier, "#888888")
            area   = row.get("community_area", "?")
            score  = row.get("urgency_score", 0)

            folium.CircleMarker(
                location=[
                    41.8 + (hash(str(area) + "i") % 100) * 0.003,
                    -87.65 + (hash(str(area) + "j") % 100) * 0.003,
                ],
                radius=10,
                color=color,
                fill=True,
                fill_color=color,
                fill_opacity=0.75,
                tooltip=(
                    f"<b>Area {area}</b><br>"
                    f"Priority: <b>{tier}</b><br>"
                    f"Urgency Score: {score}/100<br>"
                    f"Open Complaints: {row.get('complaint_count', 'N/A')}"
                ),
            ).add_to(m)

        path = self.output_dir / "infrastructure_priority.html"
        m.save(str(path))
        logger.info(f"Infrastructure map saved → {path}")
        return str(path)

    def generate_all(
        self,
        health_df: pd.DataFrame,
        crime_df: pd.DataFrame,
        cluster_df: pd.DataFrame,
        traffic_df: pd.DataFrame,
        infra_df: pd.DataFrame,
    ) -> dict:
        """Generate all four maps and return file paths."""
        return {
            "health":         self.health_score_map(health_df),
            "crime_clusters": self.crime_cluster_map(crime_df, cluster_df),
            "traffic":        self.traffic_heatmap(traffic_df),
            "infrastructure": self.infrastructure_map(infra_df),
        }
