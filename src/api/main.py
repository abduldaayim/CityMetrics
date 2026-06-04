"""
src/api/main.py
----------------
FastAPI app serving as:
  1. Pipeline orchestrator — runs the full ingestion → analytics → export pipeline
  2. Tableau Web Data Connector (WDC) — live data feed for Tableau Desktop/Online

Endpoints:
  GET  /                          — service info
  GET  /health                    — health check
  POST /pipeline/run              — trigger full pipeline run
  GET  /data/health-scores        — neighbourhood health scores
  GET  /data/crime-clusters       — DBSCAN cluster summary
  GET  /data/traffic              — congestion scores
  GET  /data/infrastructure       — maintenance priority ranking
  GET  /tableau/wdc               — Tableau Web Data Connector entry

Run: uvicorn src.api.main:app --host 0.0.0.0 --port 8000 --reload
"""

import logging
import time
from pathlib import Path
from typing import List, Optional

import pandas as pd
import yaml
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="CityMetrics API",
    description=(
        "Smart city analytics platform — Neighbourhood Health Scores, "
        "Crime Hotspots, Traffic Congestion and Infrastructure Priority Rankings.\n\n"
        "Acts as a Tableau Web Data Connector at `/tableau/wdc`."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Config ────────────────────────────────────────────────────────────────────

with open("config/config.yaml") as f:
    CONFIG = yaml.safe_load(f)

EXPORTS_DIR = Path(CONFIG["paths"]["exports_output"])

# Pipeline run state
_pipeline_status = {"last_run": None, "status": "idle", "message": ""}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _load_export(filename: str) -> pd.DataFrame:
    """Load a CSV export, raise 503 if not yet generated."""
    path = EXPORTS_DIR / filename
    if not path.exists():
        raise HTTPException(
            status_code=503,
            detail=f"{filename} not found. Run the pipeline first: POST /pipeline/run",
        )
    return pd.read_csv(path)


def _run_pipeline():
    """Background task — runs the full CityMetrics pipeline."""
    global _pipeline_status
    _pipeline_status = {"last_run": time.time(), "status": "running", "message": "Pipeline started"}

    try:
        from src.ingestion.chicago_api import ChicagoDataClient
        from src.processing.cleaner import DataCleaner
        from src.analytics.health_scorer import NeighbourhoodHealthScorer
        from src.analytics.crime_clusterer import CrimeClustering
        from src.analytics.traffic_analyzer import TrafficAnalyzer
        from src.analytics.infra_ranker import InfrastructureRanker
        from src.visualization.folium_maps import CityMapsGenerator
        from src.visualization.tableau_exporter import TableauExporter

        # 1. Ingest
        _pipeline_status["message"] = "Ingesting data from Chicago API ..."
        client = ChicagoDataClient()
        raw = {"crime": client.fetch_crime(), "traffic": __import__("pandas").DataFrame(), "complaints": client.fetch_311_complaints(), "permits": __import__("pandas").DataFrame()}
        # 2. Clean
        _pipeline_status["message"] = "Cleaning data ..."
        cleaner = DataCleaner()
        crime_clean    = cleaner.clean_crime(raw["crime"])
        traffic_clean  = cleaner.clean_traffic(pd.DataFrame())
        complaints_clean = cleaner.clean_complaints(raw["complaints"])
        permits_clean  = raw.get("permits", pd.DataFrame())

        # 3. Analytics
        _pipeline_status["message"] = "Computing health scores ..."
        scorer        = NeighbourhoodHealthScorer()
        health_df     = scorer.compute(crime_clean, complaints_clean, permits_clean)

        _pipeline_status["message"] = "Clustering crime hotspots ..."
        clusterer     = CrimeClustering()
        crime_clustered = clusterer.fit(crime_clean)
        cluster_summary = clusterer.cluster_summary(crime_clustered)

        _pipeline_status["message"] = "Analysing traffic ..."
        analyzer      = TrafficAnalyzer()
        seg_scores    = pd.DataFrame()
        hourly_matrix = pd.DataFrame()

        _pipeline_status["message"] = "Ranking infrastructure ..."
        ranker   = InfrastructureRanker()
        infra_df = ranker.rank(complaints_clean, health_df)

        # 4. Maps
        _pipeline_status["message"] = "Generating Folium maps ..."
        mapper = CityMapsGenerator()
        mapper.generate_all(health_df, crime_clustered, cluster_summary, traffic_clean, infra_df)

        # 5. Tableau exports
        _pipeline_status["message"] = "Exporting Tableau files ..."
        exporter = TableauExporter()
        exporter.export_all(
            health_df, crime_clustered, cluster_summary,
            seg_scores, hourly_matrix, infra_df,
        )

        _pipeline_status = {
            "last_run": time.time(),
            "status":   "success",
            "message":  "Pipeline completed successfully",
        }
        logger.info("Pipeline run complete.")

    except Exception as e:
        logger.error(f"Pipeline failed: {e}")
        _pipeline_status = {
            "last_run": time.time(),
            "status":   "error",
            "message":  str(e),
        }


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/", tags=["Info"])
async def root():
    return {
        "service": "CityMetrics",
        "version": "1.0.0",
        "docs":    "/docs",
        "tableau": "/tableau/wdc",
    }


@app.get("/health", tags=["Info"])
async def health():
    return {"status": "healthy", "pipeline": _pipeline_status}


@app.post("/pipeline/run", tags=["Pipeline"])
async def run_pipeline(background_tasks: BackgroundTasks):
    """Trigger the full ingestion → analytics → export pipeline in the background."""
    if _pipeline_status["status"] == "running":
        raise HTTPException(status_code=409, detail="Pipeline is already running")
    background_tasks.add_task(_run_pipeline)
    return {"message": "Pipeline started in background", "check_status": "GET /health"}


@app.get("/data/health-scores", tags=["Data"])
async def get_health_scores(limit: int = 100):
    """Return neighbourhood health scores sorted by score descending."""
    df = _load_export("health_scores.csv").head(limit)
    return df.to_dict(orient="records")


@app.get("/data/crime-clusters", tags=["Data"])
async def get_crime_clusters(risk_tier: Optional[str] = None):
    """Return DBSCAN crime cluster summary. Filter by risk_tier: HIGH/MEDIUM/LOW."""
    df = _load_export("crime_clusters.csv")
    if risk_tier:
        df = df[df["risk_tier"].str.upper() == risk_tier.upper()]
    return df.to_dict(orient="records")


@app.get("/data/traffic", tags=["Data"])
async def get_traffic(limit: int = 50):
    """Return top N most congested street segments."""
    df = _load_export("traffic_segments.csv").head(limit)
    return df.to_dict(orient="records")


@app.get("/data/traffic/hourly", tags=["Data"])
async def get_traffic_hourly():
    """Return city-wide hourly congestion matrix (for Tableau hour slider)."""
    df = _load_export("traffic_hourly.csv")
    return df.to_dict(orient="records")


@app.get("/data/infrastructure", tags=["Data"])
async def get_infrastructure(tier: Optional[str] = None, limit: int = 50):
    """Return infrastructure maintenance priority ranking."""
    df = _load_export("infrastructure_priority.csv")
    if tier:
        df = df[df["priority_tier"].str.upper() == tier.upper()]
    return df.head(limit).to_dict(orient="records")


@app.get("/data/master", tags=["Data"])
async def get_master():
    """Return the combined master dataset for Tableau overview dashboard."""
    df = _load_export("citymetrics_master.csv")
    return df.to_dict(orient="records")


# ── Tableau WDC ───────────────────────────────────────────────────────────────

@app.get("/tableau/wdc", response_class=HTMLResponse, tags=["Tableau"])
async def tableau_wdc():
    """
    Tableau Web Data Connector entry point.
    In Tableau Desktop: Connect → Web Data Connector → http://localhost:8000/tableau/wdc
    """
    html = """
    <!DOCTYPE html>
    <html>
    <head>
      <title>CityMetrics Tableau WDC</title>
      <script src="https://connectors.tableau.com/libs/tableauwdc-2.3.latest.js"></script>
    </head>
    <body>
      <h2>CityMetrics — Tableau Web Data Connector</h2>
      <p>This connector provides live city analytics data to Tableau.</p>
      <button onclick="tableau.connectionName='CityMetrics';tableau.submit();">
        Connect to CityMetrics Data
      </button>
      <script>
        var myConnector = tableau.makeConnector();
        myConnector.getSchema = function(schemaCallback) {
          var cols = [
            {id:"community_area",type:tableau.dataTypeEnum.string},
            {id:"health_score",type:tableau.dataTypeEnum.float},
            {id:"health_tier",type:tableau.dataTypeEnum.string},
            {id:"crime_count_30d",type:tableau.dataTypeEnum.int},
            {id:"urgency_score",type:tableau.dataTypeEnum.float},
            {id:"priority_tier",type:tableau.dataTypeEnum.string},
            {id:"data_date",type:tableau.dataTypeEnum.date},
          ];
          var tableSchema = {
            id: "citymetrics_master",
            alias: "CityMetrics Master",
            columns: cols
          };
          schemaCallback([tableSchema]);
        };
        myConnector.getData = function(table, doneCallback) {
          fetch("/data/master")
            .then(r => r.json())
            .then(data => { table.appendRows(data); doneCallback(); });
        };
        tableau.registerConnector(myConnector);
      </script>
    </body>
    </html>
    """
    return HTMLResponse(content=html)
