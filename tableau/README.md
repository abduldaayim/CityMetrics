# Connecting Tableau to CityMetrics

Three options — choose the one that suits you best.

---

## Option 1 — CSV (Easiest, works with Tableau Public)

1. Run the pipeline: `make pipeline`
2. Open **Tableau Desktop** or **Tableau Public**
3. Click **Connect** → **Text File**
4. Navigate to `reports/exports/`
5. Choose any of these files:
   - `citymetrics_master.csv` — best for overview dashboard
   - `health_scores.csv` — neighbourhood health choropleth
   - `crime_incidents.csv` — crime heatmap
   - `crime_clusters.csv` — hotspot bubble map
   - `traffic_segments.csv` — congestion ranking
   - `traffic_hourly.csv` — hour-of-day congestion slider
   - `infrastructure_priority.csv` — maintenance priority list

---

## Option 2 — Live Web Data Connector

1. Run the API: `make api`
2. Open **Tableau Desktop**
3. Click **Connect** → **Web Data Connector**
4. Enter URL: `http://localhost:8000/tableau/wdc`
5. Click **Connect to CityMetrics Data**
6. Data refreshes automatically every time you click **Refresh**

---

## Option 3 — Tableau REST API (for Tableau Online/Server)

```python
import tableauserverclient as TSC

server = TSC.Server("https://your-tableau-server.com")
tableau_auth = TSC.PersonalAccessTokenAuth("token_name", "token_value", "site_id")

with server.auth.sign_in(tableau_auth):
    # Publish a datasource
    datasource = TSC.DatasourceItem(project_id="your-project-id")
    datasource = server.datasources.publish(
        datasource,
        "reports/exports/citymetrics_master.csv",
        TSC.Server.PublishMode.Overwrite
    )
```

---

## Recommended Dashboards to Build

### 1. City Health Overview
- **Chart type:** Filled map or symbol map
- **Colour by:** `health_score`
- **Size by:** `health_score`
- **Tooltip:** health_tier, crime_count_30d, urgency_score
- **Filter:** health_tier (A/B/C/D/F)

### 2. Crime Hotspot Explorer
- **Chart type:** Map with circles
- **Data:** `crime_clusters.csv`
- **Size by:** `incident_count`
- **Colour by:** `risk_tier` (RED=HIGH, ORANGE=MEDIUM, GREEN=LOW)
- **Filter:** dominant_type, risk_tier

### 3. Traffic Congestion Dashboard
- **Chart type 1:** Bar chart sorted by congestion_score (traffic_segments.csv)
- **Chart type 2:** Line chart by hour (traffic_hourly.csv) with peak shading
- **Parameter:** Hour slider using hour_label field

### 4. Infrastructure Priority List
- **Chart type:** Highlight table or bar chart
- **Sort by:** priority_rank ascending
- **Colour by:** priority_tier
- **KPIs:** Total CRITICAL count, mean urgency_score, unresolved_rate

---

## Useful Calculated Fields in Tableau

```
// Risk colour coding
IF [risk_tier] = "HIGH" THEN "🔴"
ELSEIF [risk_tier] = "MEDIUM" THEN "🟠"
ELSE "🟢"
END

// Health score category label
IF [health_score] >= 80 THEN "Excellent"
ELSEIF [health_score] >= 60 THEN "Good"
ELSEIF [health_score] >= 40 THEN "Fair"
ELSE "Poor"
END

// Congestion label
IF [mean_congestion_score] > 0.7 THEN "Heavily Congested"
ELSEIF [mean_congestion_score] > 0.4 THEN "Moderate"
ELSE "Free-flowing"
END
```
