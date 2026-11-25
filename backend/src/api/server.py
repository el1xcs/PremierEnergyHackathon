"""FastAPI backend for the Moldova Grid N-k Cascade Simulator."""

from __future__ import annotations

import math
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
import pandapower as pp
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from src.engine.cascade import simulate_contingency
from src.engine.resilience import (
    MITIGATION_PRESETS,
    MitigationName,
    SweepMode,
    compare_mitigations,
)
from src.engine.scenarios import load_contingencies_csv, results_to_dataframe, run_sweep
from src.geo.population import build_catchment_geojson
from src.grid.moldova_network import GridConfig, ScenarioName, build_moldova_grid

app = FastAPI(
    title="Moldova Grid N-k Cascade Simulator API",
    version="1.0.0",
    description="DC-flow cascade, islanding, 60 MWh BESS, and WorldPop impact simulator.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Curated preset contingencies for rapid UI exploration
CURATED_CONTINGENCY_PRESETS: list[dict[str, Any]] = [
    {
        "id": "C01_ISACCEA_SINGLE",
        "label": "Isaccea 400 kV Single Line Loss (N-1)",
        "elements": ["L_ISACCEA_VULCANESTI_400"],
    },
    {
        "id": "C02_SOUTH_330_PAIR",
        "label": "Southern 330 kV Corridor N-2 (Vulcănești–MGRES + Artsyz)",
        "elements": ["L_VULCANESTI_MGRES_330", "L_VULCANESTI_ARTSYZ_330"],
    },
    {
        "id": "C03_MGRES_CHISINAU_DUAL",
        "label": "MGRES–Chișinău Dual 330 kV Lines (N-2)",
        "elements": ["L_MGRES_CHISINAU_330_1", "L_MGRES_CHISINAU_330_2"],
    },
    {
        "id": "C04_CHISINAU_TRAFO_DUAL",
        "label": "Chișinău 330/110 kV Dual Transformers (N-2)",
        "elements": ["T_CHISINAU_330_110_1", "T_CHISINAU_330_110_2"],
    },
    {
        "id": "C05_ISACCEA_NOVODNISTROVSK",
        "label": "Isaccea 400 kV + Novodnistrovsk 330 kV (N-2)",
        "elements": ["L_ISACCEA_VULCANESTI_400", "L_BALTI_NOVODNISTROVSK_330"],
    },
    {
        "id": "C06_VULCANESTI_AT",
        "label": "Vulcănești 400/330 kV Autotransformer (N-1)",
        "elements": ["T_VULCANESTI_400_330"],
    },
]

_SWEEP_CACHE: dict[tuple[str, str, float, float], dict[str, Any]] = {}


class SimulateRequest(BaseModel):
    scenario: ScenarioName = "mgres_offline"
    vulcanesti_chisinau: bool = False
    bess_60mwh: bool = False
    balti_suceava: bool = False
    outage_elements: list[str] = Field(default_factory=list)
    duration_hours: float = Field(default=4.0, gt=0.0, le=72.0)
    thermal_limit_pct: float = Field(default=100.0, gt=10.0, le=200.0)


class SweepRequest(BaseModel):
    scenario: ScenarioName = "mgres_offline"
    mode: SweepMode = "n1_and_n2_backbone"
    duration_hours: float = Field(default=4.0, gt=0.0, le=72.0)
    thermal_limit_pct: float = Field(default=100.0, gt=10.0, le=200.0)
    workers: int = Field(default=4, ge=1, le=16)
    use_cache: bool = True


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        f = float(val)
        return f if math.isfinite(f) else default
    except (TypeError, ValueError):
        return default


@app.get("/api/health")
def health() -> dict[str, str]:
    """Service liveness endpoint."""
    return {"status": "ok", "service": "moldova-grid-simulator"}


@app.get("/api/geo/zones")
def get_geo_zones() -> dict[str, Any]:
    """Return baseline Moldova Voronoi catchment GeoJSON with WorldPop populations."""
    return build_catchment_geojson()


@app.get("/api/grid")
def get_grid(
    scenario: ScenarioName = Query("mgres_offline"),
    vulcanesti_chisinau: bool = Query(False),
    bess_60mwh: bool = Query(False),
    balti_suceava: bool = Query(False),
) -> dict[str, Any]:
    """Return full bus/line/transformer topology and N-0 DC power-flow state."""
    cfg = GridConfig(
        scenario=scenario,
        vulcanesti_chisinau=vulcanesti_chisinau,
        bess_60mwh=bess_60mwh,
        balti_suceava=balti_suceava,
    )
    net = build_moldova_grid(cfg)
    pp.rundcpp(net, numba=False)

    load_by_bus = net.load.groupby("bus")["p_mw"].sum().to_dict()
    gen_by_bus = net.sgen[net.sgen["in_service"]].groupby("bus")["p_mw"].sum().to_dict()
    bess_buses = set(net.storage["bus"].astype(int).tolist()) if len(net.storage) else set()

    buses: list[dict[str, Any]] = []
    for idx, row in net.bus.iterrows():
        buses.append(
            {
                "bus_id": str(row["name"]),
                "label": str(row["label"]),
                "vn_kv": _safe_float(row["vn_kv"]),
                "lat": _safe_float(row["lat"]),
                "lon": _safe_float(row["lon"]),
                "country": str(row["country"]),
                "region": str(row["region"]),
                "is_boundary": bool(row["is_boundary"]),
                "in_service": bool(row["in_service"]),
                "load_mw": round(_safe_float(load_by_bus.get(idx, 0.0)), 2),
                "gen_mw": round(_safe_float(gen_by_bus.get(idx, 0.0)), 2),
                "population_est": int(row["population_est"]),
                "has_bess": int(idx) in bess_buses,
            }
        )

    lines: list[dict[str, Any]] = []
    for idx, row in net.line.iterrows():
        fb = int(row["from_bus"])
        tb = int(row["to_bus"])
        vn_kv = _safe_float(net.bus.loc[fb, "vn_kv"])
        cap_mva = round(math.sqrt(3.0) * vn_kv * _safe_float(row["max_i_ka"]) * int(row["parallel"]), 1)
        active = bool(row["in_service"])
        p_mw = _safe_float(net.res_line.loc[idx, "p_from_mw"]) if active else 0.0
        loading = _safe_float(net.res_line.loc[idx, "loading_percent"]) if active else 0.0
        name = str(row["name"])

        lines.append(
            {
                "name": name,
                "from_bus": str(net.bus.loc[fb, "name"]),
                "to_bus": str(net.bus.loc[tb, "name"]),
                "from_coords": [_safe_float(net.bus.loc[fb, "lat"]), _safe_float(net.bus.loc[fb, "lon"])],
                "to_coords": [_safe_float(net.bus.loc[tb, "lat"]), _safe_float(net.bus.loc[tb, "lon"])],
                "vn_kv": vn_kv,
                "length_km": round(_safe_float(row["length_km"]), 1),
                "capacity_mva": cap_mva,
                "p_from_mw": round(p_mw, 2),
                "loading_percent": round(loading, 2),
                "in_service": active,
                "is_mitigation": name in ("L_VULCANESTI_CHISINAU_400", "L_SUCEAVA_BALTI_400"),
            }
        )

    trafos: list[dict[str, Any]] = []
    for idx, row in net.trafo.iterrows():
        active = bool(row["in_service"])
        trafos.append(
            {
                "name": str(row["name"]),
                "hv_bus": str(net.bus.loc[int(row["hv_bus"]), "name"]),
                "lv_bus": str(net.bus.loc[int(row["lv_bus"]), "name"]),
                "sn_mva": _safe_float(row["sn_mva"]),
                "p_hv_mw": round(_safe_float(net.res_trafo.loc[idx, "p_hv_mw"]) if active else 0.0, 2),
                "loading_percent": round(_safe_float(net.res_trafo.loc[idx, "loading_percent"]) if active else 0.0, 2),
                "in_service": active,
            }
        )

    active_lines = [l for l in lines if l["in_service"]]
    active_trafos = [t for t in trafos if t["in_service"]]
    active_sgen = net.sgen[net.sgen["in_service"]]
    domestic_gen = float(active_sgen[~active_sgen["name"].str.startswith("IMP_")]["p_mw"].sum())
    secondary_imp = float(active_sgen[active_sgen["name"].str.startswith("IMP_")]["p_mw"].sum())
    slack_imp = _safe_float(net.res_ext_grid["p_mw"].sum())

    summary = {
        "scenario": scenario,
        "vulcanesti_chisinau": vulcanesti_chisinau,
        "bess_60mwh": bess_60mwh,
        "balti_suceava": balti_suceava,
        "active_buses": int(net.bus["in_service"].sum()),
        "active_lines": len(active_lines),
        "active_trafos": len(active_trafos),
        "total_load_mw": round(float(net.load["p_mw"].sum()), 2),
        "domestic_gen_mw": round(domestic_gen, 2),
        "ro_ua_import_mw": round(slack_imp + secondary_imp, 2),
        "max_line_loading_pct": max((l["loading_percent"] for l in active_lines), default=0.0),
        "max_trafo_loading_pct": max((t["loading_percent"] for t in active_trafos), default=0.0),
    }

    return {
        "summary": summary,
        "buses": buses,
        "lines": lines,
        "trafos": trafos,
        "contingencies_presets": CURATED_CONTINGENCY_PRESETS,
    }


@app.post("/api/simulate")
def simulate(req: SimulateRequest) -> dict[str, Any]:
    """Simulate a single N-k contingency and return cascade trace + WorldPop GeoJSON."""
    cfg = GridConfig(
        scenario=req.scenario,
        vulcanesti_chisinau=req.vulcanesti_chisinau,
        bess_60mwh=req.bess_60mwh,
        balti_suceava=req.balti_suceava,
    )
    net = build_moldova_grid(cfg)
    try:
        res = simulate_contingency(
            net,
            outage_elements=req.outage_elements,
            duration_hours=req.duration_hours,
            thermal_limit_pct=req.thermal_limit_pct,
        )
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    zones_geojson = build_catchment_geojson(
        bus_shed_fraction=res.bus_shed_fraction,
        islanded_buses=res.islanded_buses,
        blacked_out_buses=res.blacked_out_buses,
    )
    payload = res.to_dict()
    payload["zones_geojson"] = zones_geojson
    return payload


@app.post("/api/sweep")
def sweep(req: SweepRequest) -> dict[str, Any]:
    """Run (or serve cached) exhaustive N-1/N-2 sweep and mitigation delta report."""
    cache_key = (req.scenario, req.mode, round(req.duration_hours, 3), round(req.thermal_limit_pct, 2))
    if req.use_cache and cache_key in _SWEEP_CACHE:
        return _SWEEP_CACHE[cache_key]

    report = compare_mitigations(
        scenario=req.scenario,
        mode=req.mode,
        duration_hours=req.duration_hours,
        thermal_limit_pct=req.thermal_limit_pct,
        workers=req.workers,
    )
    _SWEEP_CACHE[cache_key] = report
    return report


@app.post("/api/score-csv")
async def score_csv(
    file: UploadFile = File(...),
    scenario: ScenarioName = Query("mgres_offline"),
    mitigation: MitigationName = Query("baseline"),
    duration_hours: float = Query(4.0, gt=0.0, le=72.0),
) -> dict[str, Any]:
    """Upload a judge-style N-1/N-2 CSV file and score MWh unserved per contingency."""
    if mitigation not in MITIGATION_PRESETS:
        raise HTTPException(status_code=400, detail=f"Unknown mitigation: {mitigation}")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded CSV file is empty.")

    cfg = GridConfig(scenario=scenario, **MITIGATION_PRESETS[mitigation])
    net = build_moldova_grid(cfg)

    with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as tmp:
        tmp.write(raw_bytes)
        tmp_path = Path(tmp.name)

    try:
        contingencies = load_contingencies_csv(tmp_path, net=net)
        results = run_sweep(net, contingencies=contingencies, duration_hours=duration_hours, workers=1)
        df = results_to_dataframe(results)
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        tmp_path.unlink(missing_ok=True)

    return {
        "scenario": scenario,
        "mitigation": mitigation,
        "duration_hours": duration_hours,
        "count": int(len(df)),
        "total_mwh_unserved": round(float(df["mwh_unserved"].sum()), 2),
        "max_mwh_unserved": round(float(df["mwh_unserved"].max()), 2),
        "rows": df.to_dict(orient="records"),
    }
