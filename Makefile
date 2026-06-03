# CityMetrics — Makefile

.PHONY: help install pipeline ingest process analyze visualize api scheduler test clean

help:
	@echo ""
	@echo "  CityMetrics — Available commands"
	@echo "  ────────────────────────────────────────────────────────"
	@echo "  make install      Install Python dependencies"
	@echo "  make pipeline     Run the complete analytics pipeline"
	@echo "  make ingest       Ingest data from city APIs only"
	@echo "  make analyze      Run analytics models only"
	@echo "  make visualize    Generate maps and Tableau exports"
	@echo "  make api          Start the FastAPI server"
	@echo "  make scheduler    Start the daily ingestion scheduler"
	@echo "  make test         Run the test suite"
	@echo "  make clean        Remove generated files"
	@echo ""

install:
	pip install -r requirements.txt

pipeline:
	python -m src.pipeline

ingest:
	python -m src.ingestion.chicago_api

analyze:
	python -c " \
	from src.analytics.health_scorer import NeighbourhoodHealthScorer; \
	from src.analytics.crime_clusterer import CrimeClustering; \
	print('Analytics modules loaded OK') \
	"

visualize:
	python -c " \
	from src.visualization.tableau_exporter import TableauExporter; \
	from src.visualization.folium_maps import CityMapsGenerator; \
	print('Visualisation modules loaded OK') \
	"

api:
	uvicorn src.api.main:app --host 0.0.0.0 --port 8000 --reload

scheduler:
	python -m src.ingestion.scheduler

test:
	pytest tests/ -v --tb=short

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true
	rm -rf reports/maps/*.html reports/exports/*.csv
	@echo "Cleaned."
