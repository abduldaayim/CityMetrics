"""
tests/test_analytics.py
------------------------
Unit tests for CityMetrics analytics modules.
Run: pytest tests/test_analytics.py -v
"""

import numpy as np
import pandas as pd
import pytest

from src.analytics.crime_clusterer import CrimeClustering
from src.analytics.health_scorer import NeighbourhoodHealthScorer
from src.analytics.traffic_analyzer import TrafficAnalyzer
from src.analytics.infra_ranker import InfrastructureRanker


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def sample_crime_df():
    rng = np.random.default_rng(42)
    n = 300
    return pd.DataFrame({
        "date":           pd.date_range("2024-01-01", periods=n, freq="h"),
        "primary_type":   rng.choice(["THEFT", "BATTERY", "ASSAULT", "ROBBERY"], n),
        "latitude":       rng.uniform(41.7, 42.0, n),
        "longitude":      rng.uniform(-87.9, -87.5, n),
        "community_area": rng.choice([str(i) for i in range(1, 20)], n),
        "cluster_id":     -1,
    })


@pytest.fixture
def sample_complaints_df():
    rng = np.random.default_rng(42)
    n = 200
    return pd.DataFrame({
        "created_date":              pd.date_range("2024-01-01", periods=n, freq="2h"),
        "sr_type":                   rng.choice(["POTHOLE", "GRAFFITI", "STREET LIGHT"], n),
        "community_area":            rng.choice([str(i) for i in range(1, 20)], n),
        "latitude":                  rng.uniform(41.7, 42.0, n),
        "longitude":                 rng.uniform(-87.9, -87.5, n),
        "is_resolved":               rng.choice([True, False], n),
        "complaint_category_weight": rng.choice([1.0, 2.0], n),
        "complaint_age_days":        rng.integers(1, 180, n),
    })


@pytest.fixture
def sample_traffic_df():
    rng = np.random.default_rng(42)
    n = 100
    speed = rng.uniform(5, 45, n)
    return pd.DataFrame({
        "segmentid":        [f"seg_{i}" for i in range(n)],
        "street":           rng.choice(["Michigan Ave", "Lake Shore Dr", "State St"], n),
        "speed":            speed,
        "congestion_ratio": (speed / 30).clip(0, 1),
        "is_congested":     speed < 18,
        "hour":             rng.integers(0, 24, n),
    })


# ── Health Scorer ─────────────────────────────────────────────────────────────

class TestHealthScorer:

    def test_compute_returns_dataframe(self, sample_crime_df, sample_complaints_df):
        scorer = NeighbourhoodHealthScorer()
        result = scorer.compute(sample_crime_df, sample_complaints_df)
        assert isinstance(result, pd.DataFrame)
        assert "health_score" in result.columns
        assert "health_tier" in result.columns

    def test_scores_in_range(self, sample_crime_df, sample_complaints_df):
        scorer = NeighbourhoodHealthScorer()
        result = scorer.compute(sample_crime_df, sample_complaints_df)
        assert result["health_score"].between(0, 100).all()

    def test_tiers_valid(self, sample_crime_df, sample_complaints_df):
        scorer = NeighbourhoodHealthScorer()
        result = scorer.compute(sample_crime_df, sample_complaints_df)
        valid_tiers = {"A", "B", "C", "D", "F"}
        assert set(result["health_tier"].astype(str).unique()).issubset(valid_tiers | {"nan"})

    def test_summary_keys(self, sample_crime_df, sample_complaints_df):
        scorer = NeighbourhoodHealthScorer()
        result = scorer.compute(sample_crime_df, sample_complaints_df)
        summary = scorer.summary(result)
        assert "mean_score" in summary
        assert "total_areas" in summary


# ── Crime Clusterer ───────────────────────────────────────────────────────────

class TestCrimeClustering:

    def test_fit_adds_cluster_id(self, sample_crime_df):
        clusterer = CrimeClustering()
        result = clusterer.fit(sample_crime_df)
        assert "cluster_id" in result.columns

    def test_cluster_ids_are_integers(self, sample_crime_df):
        clusterer = CrimeClustering()
        result = clusterer.fit(sample_crime_df)
        assert result["cluster_id"].dtype in [np.int32, np.int64, int]

    def test_noise_label_is_minus_one(self, sample_crime_df):
        clusterer = CrimeClustering()
        result = clusterer.fit(sample_crime_df)
        assert -1 in result["cluster_id"].values

    def test_cluster_summary_columns(self, sample_crime_df):
        clusterer = CrimeClustering()
        clustered = clusterer.fit(sample_crime_df)
        summary   = clusterer.cluster_summary(clustered)
        if not summary.empty:
            assert "centroid_lat"    in summary.columns
            assert "centroid_lng"    in summary.columns
            assert "incident_count"  in summary.columns
            assert "risk_tier"       in summary.columns


# ── Traffic Analyzer ──────────────────────────────────────────────────────────

class TestTrafficAnalyzer:

    def test_segment_scores(self, sample_traffic_df):
        analyzer = TrafficAnalyzer()
        result   = analyzer.segment_congestion_scores(sample_traffic_df)
        assert "congestion_score" in result.columns
        assert result["congestion_score"].between(0, 1).all()

    def test_hourly_matrix_24_rows(self, sample_traffic_df):
        analyzer = TrafficAnalyzer()
        result   = analyzer.hourly_congestion_matrix(sample_traffic_df)
        assert len(result) <= 24

    def test_peak_vs_offpeak_keys(self, sample_traffic_df):
        analyzer = TrafficAnalyzer()
        result   = analyzer.peak_vs_offpeak(sample_traffic_df)
        assert "morning_peak" in result
        assert "off_peak"     in result


# ── Infrastructure Ranker ─────────────────────────────────────────────────────

class TestInfrastructureRanker:

    def test_rank_returns_dataframe(self, sample_complaints_df):
        ranker = InfrastructureRanker()
        result = ranker.rank(sample_complaints_df)
        assert isinstance(result, pd.DataFrame)
        assert "priority_rank" in result.columns
        assert "priority_tier" in result.columns

    def test_rank_is_sequential(self, sample_complaints_df):
        ranker = InfrastructureRanker()
        result = ranker.rank(sample_complaints_df)
        assert result["priority_rank"].iloc[0] == 1

    def test_urgency_score_in_range(self, sample_complaints_df):
        ranker = InfrastructureRanker()
        result = ranker.rank(sample_complaints_df)
        assert result["urgency_score"].between(0, 100).all()

    def test_tiers_are_valid(self, sample_complaints_df):
        ranker = InfrastructureRanker()
        result = ranker.rank(sample_complaints_df)
        valid  = {"CRITICAL", "HIGH", "MEDIUM", "LOW"}
        assert set(result["priority_tier"].astype(str).unique()).issubset(valid | {"nan"})
