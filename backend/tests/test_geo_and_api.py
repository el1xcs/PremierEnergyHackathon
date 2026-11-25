"""Tests for WorldPop Voronoi catchment zones and FastAPI REST endpoints."""

import sys
from pathlib import Path

from fastapi.testclient import TestClient
from shapely.geometry import Point, shape

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from src.api.server import app
from src.geo.population import _moldova_border_polygon, build_catchment_geojson
from src.grid.moldova_network import BUS_SPECS

client = TestClient(app)


def test_voronoi_zones_valid_and_population_consistent() -> None:
    """All 19 MD load buses sit inside Moldova's border and yield valid GeoJSON cells."""
    border = _moldova_border_polygon()
    md_load_buses = [s for s in BUS_SPECS if s.country == "MD" and s.load_weight > 0.0]

    for spec in md_load_buses:
        assert border.contains(Point(spec.lon, spec.lat)), f"{spec.bus_id} outside border polygon"

    fc = build_catchment_geojson(
        bus_shed_fraction={"MD_CAHUL_110": 0.5, "MD_CHISINAU_110": 1.0},
        islanded_buses=["MD_CAHUL_110"],
        blacked_out_buses=["MD_CHISINAU_110"],
    )
    assert fc["type"] == "FeatureCollection"
    assert len(fc["features"]) == len(md_load_buses)

    expected_pop = sum(s.population_est for s in md_load_buses)
    assert fc["metadata"]["total_population"] == expected_pop

    by_id = {f["properties"]["bus_id"]: f for f in fc["features"]}
    for bus_id, feat in by_id.items():
        geom = shape(feat["geometry"])
        assert geom.is_valid and not geom.is_empty, f"Invalid geometry for {bus_id}"

    assert by_id["MD_CHISINAU_110"]["properties"]["status"] == "blackout"
    assert by_id["MD_CAHUL_110"]["properties"]["status"] == "islanded"
    assert by_id["MD_CAHUL_110"]["properties"]["people_affected"] == round(130000 * 0.5)


def test_api_health_grid_and_geo_zones() -> None:
    """Health, /api/grid, and /api/geo/zones endpoints respond with expected structures."""
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    r_grid = client.get("/api/grid?scenario=mgres_offline&vulcanesti_chisinau=true&bess_60mwh=true")
    assert r_grid.status_code == 200
    data = r_grid.json()
    assert data["summary"]["vulcanesti_chisinau"] is True
    assert data["summary"]["bess_60mwh"] is True
    assert any(l["name"] == "L_VULCANESTI_CHISINAU_400" and l["in_service"] for l in data["lines"])
    assert any(b["has_bess"] for b in data["buses"])

    r_zones = client.get("/api/geo/zones")
    assert r_zones.status_code == 200
    assert len(r_zones.json()["features"]) == 19


def test_api_simulate_southern_n2_and_invalid_element() -> None:
    """/api/simulate computes cascade + WorldPop zones and rejects unknown elements."""
    r_base = client.post(
        "/api/simulate",
        json={
            "scenario": "mgres_offline",
            "vulcanesti_chisinau": False,
            "outage_elements": ["L_VULCANESTI_MGRES_330", "L_VULCANESTI_ARTSYZ_330"],
        },
    )
    assert r_base.status_code == 200
    base_json = r_base.json()
    assert base_json["mwh_unserved"] > 0.0
    assert base_json["cascade_depth"] >= 1
    assert base_json["zones_geojson"]["metadata"]["total_people_affected"] > 0

    r_mit = client.post(
        "/api/simulate",
        json={
            "scenario": "mgres_offline",
            "vulcanesti_chisinau": True,
            "outage_elements": ["L_VULCANESTI_MGRES_330", "L_VULCANESTI_ARTSYZ_330"],
        },
    )
    assert r_mit.status_code == 200
    assert r_mit.json()["mwh_unserved"] == 0.0

    r_bad = client.post(
        "/api/simulate",
        json={"outage_elements": ["DOES_NOT_EXIST"]},
    )
    assert r_bad.status_code == 400


def test_api_score_csv_and_sweep() -> None:
    """/api/score-csv scores uploaded CSV and /api/sweep returns resilience deltas."""
    sample_csv = BACKEND_DIR / "data" / "sample_n2.csv"
    with sample_csv.open("rb") as f:
        r_score = client.post(
            "/api/score-csv?scenario=mgres_offline&mitigation=baseline",
            files={"file": ("sample_n2.csv", f, "text/csv")},
        )
    assert r_score.status_code == 200
    score_json = r_score.json()
    assert score_json["count"] == 18
    assert score_json["total_mwh_unserved"] > 0.0

    r_sweep = client.post(
        "/api/sweep",
        json={"scenario": "mgres_offline", "mode": "n1", "workers": 1},
    )
    assert r_sweep.status_code == 200
    sweep_json = r_sweep.json()
    assert "deltas" in sweep_json
    assert "summaries" in sweep_json
    assert len(sweep_json["deltas"]) >= 3
