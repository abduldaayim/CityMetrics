# 🏙️ CityMetrics

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11-blue?style=for-the-badge&logo=python" />
  <img src="https://img.shields.io/badge/Tableau-Ready-E97627?style=for-the-badge&logo=tableau" />
  <img src="https://img.shields.io/badge/GeoPandas-0.14-green?style=for-the-badge" />
  <img src="https://img.shields.io/badge/DBSCAN-Clustering-purple?style=for-the-badge" />
  <img src="https://img.shields.io/badge/FastAPI-0.109-green?style=for-the-badge&logo=fastapi" />
  <img src="https://img.shields.io/badge/Open_Data-Chicago_NYC-orange?style=for-the-badge" />
</p>

> **Smart city analytics platform** — ingests live Chicago & NYC open data APIs daily, computes neighbourhood health scores, clusters crime hotspots with DBSCAN, analyses traffic congestion patterns, ranks infrastructure maintenance priorities, and exports everything into Tableau-ready formats with interactive Folium maps.

---

## 📌 Table of Contents
- [Overview](#-overview)
- [Architecture](#-architecture)
- [Key Features](#-key-features)
- [Tech Stack](#-tech-stack)
- [Project Structure](#-project-structure)
- [Quick Start](#-quick-start)
- [Running the Pipeline](#-running-the-pipeline)
- [Tableau Integration](#-tableau-integration)
- [API Reference](#-api-reference)
- [Datasets](#-datasets)
- [Contributing](#-contributing)

---

## 🔍 Overview

CityMetrics is a **production-grade urban data analytics pipeline** that turns raw municipal open data into actionable city intelligence. It combines:

- **Automated daily ingestion** from Chicago Data Portal & NYC Open Data APIs
- **Neighbourhood Health Score** — composite index combining crime, income, transit access, green space and infrastructure quality
- **DBSCAN Crime Clustering** — identifies spatial hotspots without assuming number of clusters
- **Traffic Congestion Analysis** — time-of-day patterns, bottleneck detection, congestion scoring
- **Infrastructure Priority Ranking** — ML model that ranks roads, bridges and public assets by maintenance urgency
- **Folium Interactive Maps** — browser-ready heatmaps, choropleth maps and cluster visualisations
- **Tableau Web Data Connector** — FastAPI endpoint that feeds data directly into Tableau Desktop/Online
- **Tableau-ready CSV/Hyper exports** — pre-shaped data for instant dashboard building

---

## 🏗️ Architecture

```
  Open Data APIs
  ┌─────────────────────────────────────────┐
  │  Chicago Data Portal  │  NYC Open Data  │
  └──────────┬────────────┴────────┬────────┘
             │  daily scheduled    │
             ▼                     ▼
  ┌──────────────────────────────────────────┐
  │           Ingestion Layer                │
  │  chicago_api.py    nyc_api.py            │
  │  scheduler.py (APScheduler daily job)    │
  └──────────────────┬───────────────────────┘
                     │
                     ▼
  ┌──────────────────────────────────────────┐
  │         Processing Layer                 │
  │  cleaner.py → feature_engineer.py        │
  │  aggregator.py (neighbourhood rollup)    │
  └──────────────────┬───────────────────────┘
                     │
         ┌───────────┴───────────┐
         ▼                       ▼
  ┌─────────────┐      ┌──────────────────────┐
  │  Analytics  │      │   Visualisation       │
  │             │      │                       │
  │ health_     │      │  folium_maps.py        │
  │ scorer.py   │      │  (HTML interactive)    │
  │             │      │                       │
  │ crime_      │      │  tableau_exporter.py  │
  │ clusterer.py│      │  (.csv + .hyper)      │
  │             │      └──────────────────────┘
  │ traffic_    │
  │ analyzer.py │      ┌──────────────────────┐
  │             │      │   FastAPI             │
  │ infra_      │─────▶│   Web Data Connector  │
  │ ranker.py   │      │   (Tableau live feed) │
  └─────────────┘      └──────────────────────┘
```

---

## ✨ Key Features

| Feature | Description |
|---------|-------------|
| Daily data ingestion | Pulls crime, traffic, 311 and permit data from open APIs |
| Neighbourhood Health Score | Composite 0–100 index across 5 urban dimensions |
| DBSCAN Crime Clustering | Spatial hotspot detection with noise filtering |
| Traffic Congestion Heatmap | Hourly congestion scores by street segment |
| Infrastructure Priority Rank | Random Forest model ranking maintenance urgency |
| Folium Interactive Maps | Browser-rendered choropleth + cluster maps |
| Tableau WDC API | Live data connector for Tableau Desktop/Online |
| Hyper file export | Tableau Data Extract for offline use |

---

## 🛠️ Tech Stack

| Category | Tools |
|----------|-------|
| Data Ingestion | requests, Socrata API (Chicago/NYC), APScheduler |
| Geospatial | GeoPandas, Shapely, Folium, pyproj |
| Analytics | scikit-learn (DBSCAN, Random Forest), pandas, NumPy |
| Visualisation | Folium, matplotlib, seaborn, Plotly |
| Tableau Integration | tableauserverclient, pantab (Hyper), FastAPI WDC |
| API | FastAPI, Pydantic, Uvicorn |
| Config | PyYAML, python-dotenv |
| Testing | pytest |

---

## 📁 Project Structure

```
CityMetrics/
├── config/
│   └── config.yaml              # API keys, city settings, score weights
├── data/
│   ├── raw/                     # Raw API responses (gitignored)
│   └── processed/               # Cleaned, aggregated data (gitignored)
├── notebooks/
│   ├── 01_data_exploration.ipynb
│   ├── 02_neighbourhood_scoring.ipynb
│   ├── 03_crime_clustering.ipynb
│   └── 04_tableau_prep.ipynb
├── reports/
│   ├── maps/                    # Generated Folium HTML maps
│   └── exports/                 # Tableau CSV and Hyper exports
├── src/
│   ├── ingestion/
│   │   ├── chicago_api.py       # Chicago Data Portal client
│   │   ├── nyc_api.py           # NYC Open Data client
│   │   └── scheduler.py         # Daily scheduled ingestion
│   ├── processing/
│   │   ├── cleaner.py           # Raw data cleaning
│   │   ├── feature_engineer.py  # Feature creation
│   │   └── aggregator.py        # Neighbourhood-level rollup
│   ├── analytics/
│   │   ├── health_scorer.py     # Composite neighbourhood health score
│   │   ├── crime_clusterer.py   # DBSCAN spatial clustering
│   │   ├── traffic_analyzer.py  # Congestion pattern analysis
│   │   └── infra_ranker.py      # Infrastructure priority model
│   ├── visualization/
│   │   ├── folium_maps.py       # Interactive HTML maps
│   │   └── tableau_exporter.py  # Tableau-ready data exports
│   └── api/
│       └── main.py              # FastAPI Tableau Web Data Connector
├── tableau/
│   └── README.md                # Step-by-step Tableau connection guide
├── tests/
│   ├── test_ingestion.py
│   ├── test_analytics.py
│   └── test_processing.py
├── requirements.txt
├── Makefile
├── .env.example
├── .gitignore
└── README.md
```

---

## ⚡ Quick Start

### Prerequisites
- Python 3.11+
- Tableau Desktop or Tableau Public (free)
- Free Chicago Data Portal app token (optional but recommended)

### 1. Clone & install
```bash
git clone https://github.com/YOUR_USERNAME/CityMetrics.git
cd CityMetrics

python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure
```bash
cp .env.example .env
# Edit .env and add your Chicago Data Portal app token (optional)
```

### 3. Run the full pipeline
```bash
make pipeline
```

This will:
1. Ingest crime, traffic and 311 data from Chicago & NYC APIs
2. Clean and aggregate to neighbourhood level
3. Compute health scores, crime clusters and congestion scores
4. Rank infrastructure maintenance priorities
5. Generate Folium interactive maps in `reports/maps/`
6. Export Tableau-ready files to `reports/exports/`

### 4. View your maps
```bash
open reports/maps/neighbourhood_health.html
open reports/maps/crime_clusters.html
open reports/maps/traffic_heatmap.html
```

### 5. Open in Tableau
See [`tableau/README.md`](tableau/README.md) for step-by-step connection guide.

---

## 🚀 Running the Pipeline

### Run everything at once
```bash
make pipeline
```

### Run individual steps
```bash
make ingest       # Pull latest data from APIs
make process      # Clean and engineer features
make analyze      # Run all analytics models
make visualize    # Generate maps and exports
```

### Start the live Tableau WDC API
```bash
make api
# Open http://localhost:8000/docs
```

### Schedule daily automatic ingestion
```bash
make scheduler
# Runs daily at 2:00 AM, pulling fresh city data
```

---

## 📊 Tableau Integration

Three ways to connect Tableau to CityMetrics data:

### Option 1 — CSV (Easiest)
1. Run `make pipeline`
2. Open Tableau Desktop
3. Connect → Text File → select any file from `reports/exports/`
4. Start building your dashboard

### Option 2 — Hyper file (Fastest)
1. Run `make pipeline`
2. Open Tableau Desktop
3. Connect → Tableau Extract → select `reports/exports/citymetrics.hyper`

### Option 3 — Live Web Data Connector
1. Run `make api`
2. Open Tableau Desktop
3. Connect → Web Data Connector
4. Enter: `http://localhost:8000/tableau/wdc`
5. Data updates automatically every time you refresh

### Recommended Tableau dashboards to build
- **City Health Map** — choropleth by neighbourhood health score
- **Crime Hotspot Explorer** — cluster map with time filter
- **Traffic Congestion Dashboard** — heatmap with hour-of-day slider
- **Infrastructure Priority List** — ranked table with drill-down

---

## 📡 API Reference

### `GET /data/health-scores`
Returns neighbourhood health scores for all areas.

### `GET /data/crime-clusters`
Returns DBSCAN crime cluster centroids and member counts.

### `GET /data/traffic`
Returns congestion scores by street segment and hour.

### `GET /data/infrastructure`
Returns infrastructure priority rankings.

### `GET /tableau/wdc`
Tableau Web Data Connector entry point.

Full interactive docs: `http://localhost:8000/docs`

---

## 📦 Datasets

All data is free and publicly available:

| Dataset | Source | Update Frequency |
|---------|--------|-----------------|
| Chicago Crime | Chicago Data Portal | Daily |
| Chicago Traffic | Chicago Data Portal | Real-time |
| Chicago 311 (Infrastructure) | Chicago Data Portal | Daily |
| NYC Crime (NYPD) | NYC Open Data | Monthly |
| NYC Traffic Speed | NYC Open Data | Real-time |
| NYC 311 Complaints | NYC Open Data | Daily |

No API key required (rate limits apply without one).
Free Chicago app token: https://data.cityofchicago.org/profile/app_tokens

---

## 🤝 Contributing

1. Fork the repository
2. Create your branch: `git checkout -b feature/add-weather-layer`
3. Commit: `git commit -m "feat: add weather impact on crime analysis"`
4. Push: `git push origin feature/add-weather-layer`
5. Open a Pull Request

---

## 📄 License

MIT License — see [LICENSE](LICENSE) for details.

---

<p align="center">Built with ❤️ | Give it a ⭐ if you found this useful!</p>
