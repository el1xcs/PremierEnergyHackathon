"""Resilience curve construction and mitigation delta comparison."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal, Sequence

import numpy as np

from src.engine.cascade import CascadeResult
from src.engine.scenarios import (
    ContingencySpec,
    generate_n1_contingencies,
    generate_n2_contingencies,
    run_sweep,
)
from src.grid.moldova_network import GridConfig, ScenarioName, build_moldova_grid

MitigationName = Literal[
    "baseline",
    "vulcanesti_chisinau",
    "bess_60mwh",
    "balti_suceava",
    "vc_plus_bess",
    "all_mitigations",
]

SweepMode = Literal["n1", "n2_backbone", "n1_and_n2_backbone", "n2_all", "all"]

# Approximate public CAPEX estimates (USD millions) for cost-effectiveness ranking
MITIGATION_CAPEX_MUSD: dict[str, float] = {
    "baseline": 0.0,
    "vulcanesti_chisinau": 66.0,  # ~EUR 61M World Bank / EBRD / EU project
    "bess_60mwh": 24.0,           # 30 MW / 60 MWh utility-scale BESS
    "balti_suceava": 45.0,        # Planned 400 kV RO-MD northern interconnector
    "vc_plus_bess": 90.0,
    "all_mitigations": 135.0,
}

MITIGATION_PRESETS: dict[str, dict[str, bool]] = {
    "baseline": {"vulcanesti_chisinau": False, "bess_60mwh": False, "balti_suceava": False},
    "vulcanesti_chisinau": {"vulcanesti_chisinau": True, "bess_60mwh": False, "balti_suceava": False},
    "bess_60mwh": {"vulcanesti_chisinau": False, "bess_60mwh": True, "balti_suceava": False},
    "balti_suceava": {"vulcanesti_chisinau": False, "bess_60mwh": False, "balti_suceava": True},
    "vc_plus_bess": {"vulcanesti_chisinau": True, "bess_60mwh": True, "balti_suceava": False},
    "all_mitigations": {"vulcanesti_chisinau": True, "bess_60mwh": True, "balti_suceava": True},
}

MITIGATION_LABELS: dict[str, str] = {
    "baseline": "Baseline (No New Investments)",
    "vulcanesti_chisinau": "+ 400 kV Vulcănești–Chișinău",
    "bess_60mwh": "+ 60 MWh BESS (Rădeni/Strășeni)",
    "balti_suceava": "+ 400 kV Bălți–Suceava",
    "vc_plus_bess": "+ Vulcănești–Chișinău & 60 MWh BESS",
    "all_mitigations": "+ All Three Investments",
}


@dataclass(frozen=True)
class CurvePoint:
    """Single point on a ranked resilience exceedance curve."""

    rank: int
    percentile: float
    mwh_unserved: float
    mw_shed_peak: float
    contingency_id: str


@dataclass(frozen=True)
class ResilienceSummary:
    """Aggregate resilience KPIs and curve points for one grid configuration."""

    mitigation_key: str
    label: str
    config: dict[str, Any]
    total_contingencies: int
    total_mwh_unserved: float
    mean_mwh_unserved: float
    p95_mwh_unserved: float
    max_mwh_unserved: float
    worst_contingency_id: str
    zero_loss_count: int
    cascade_count: int
    islanding_count: int
    total_people_affected_sum: int
    max_people_affected: int
    curve_points: list[CurvePoint]


@dataclass(frozen=True)
class ImprovedContingency:
    """One contingency whose unserved energy dropped under a mitigation."""

    contingency_id: str
    baseline_mwh: float
    mitigated_mwh: float
    mwh_saved: float


@dataclass(frozen=True)
class MitigationDelta:
    """Resilience-curve improvement relative to the unmitigated baseline."""

    mitigation_key: str
    label: str
    total_mwh_saved: float
    pct_mwh_reduction: float
    max_mwh_delta: float
    cascades_prevented: int
    contingencies_improved: int
    new_zero_loss_contingencies: int
    max_people_saved: int
    est_capex_musd: float
    mwh_saved_per_musd: float
    top_improved_contingencies: list[ImprovedContingency]


def compute_resilience_summary(
    mitigation_key: str,
    config: GridConfig,
    results: Sequence[CascadeResult],
) -> ResilienceSummary:
    """Compute aggregate resilience KPIs and the ranked exceedance curve."""
    ordered = sorted(
        results,
        key=lambda r: (r.mwh_unserved, r.mw_shed_peak, r.contingency_id),
        reverse=True,
    )
    n = len(ordered)
    mwh_arr = np.array([r.mwh_unserved for r in ordered], dtype=float) if n else np.array([0.0])

    curve_points = [
        CurvePoint(
            rank=idx,
            percentile=round(100.0 * idx / n, 2),
            mwh_unserved=res.mwh_unserved,
            mw_shed_peak=res.mw_shed_peak,
            contingency_id=res.contingency_id,
        )
        for idx, res in enumerate(ordered, start=1)
    ]

    return ResilienceSummary(
        mitigation_key=mitigation_key,
        label=MITIGATION_LABELS.get(mitigation_key, mitigation_key),
        config={
            "scenario": config.scenario,
            "vulcanesti_chisinau": config.vulcanesti_chisinau,
            "bess_60mwh": config.bess_60mwh,
            "balti_suceava": config.balti_suceava,
        },
        total_contingencies=n,
        total_mwh_unserved=round(float(mwh_arr.sum()), 2),
        mean_mwh_unserved=round(float(mwh_arr.mean()), 2),
        p95_mwh_unserved=round(float(np.percentile(mwh_arr, 95)), 2),
        max_mwh_unserved=round(float(mwh_arr.max()), 2),
        worst_contingency_id=ordered[0].contingency_id if ordered else "",
        zero_loss_count=sum(1 for r in ordered if r.mwh_unserved <= 1e-6),
        cascade_count=sum(1 for r in ordered if r.cascade_depth > 0),
        islanding_count=sum(1 for r in ordered if len(r.islanded_buses) > 0),
        total_people_affected_sum=sum(r.people_affected for r in ordered),
        max_people_affected=max((r.people_affected for r in ordered), default=0),
        curve_points=curve_points,
    )


def compute_mitigation_delta(
    baseline_summary: ResilienceSummary,
    baseline_results: Sequence[CascadeResult],
    mitigated_summary: ResilienceSummary,
    mitigated_results: Sequence[CascadeResult],
    est_capex_musd: float,
) -> MitigationDelta:
    """Compare a mitigated sweep against the baseline across matched contingencies."""
    base_map = {r.contingency_id: r for r in baseline_results}
    mit_map = {r.contingency_id: r for r in mitigated_results}

    total_saved = round(baseline_summary.total_mwh_unserved - mitigated_summary.total_mwh_unserved, 2)
    pct_reduction = (
        round(100.0 * total_saved / baseline_summary.total_mwh_unserved, 2)
        if baseline_summary.total_mwh_unserved > 1e-6
        else 0.0
    )

    improved_list: list[ImprovedContingency] = []
    new_zero = 0
    for cid, base_res in base_map.items():
        mit_res = mit_map.get(cid)
        if mit_res is None:
            continue
        saved = round(base_res.mwh_unserved - mit_res.mwh_unserved, 2)
        if saved > 1e-6:
            improved_list.append(
                ImprovedContingency(
                    contingency_id=cid,
                    baseline_mwh=base_res.mwh_unserved,
                    mitigated_mwh=mit_res.mwh_unserved,
                    mwh_saved=saved,
                )
            )
            if base_res.mwh_unserved > 1e-6 and mit_res.mwh_unserved <= 1e-6:
                new_zero += 1

    improved_list.sort(key=lambda item: item.mwh_saved, reverse=True)
    mwh_per_musd = round(total_saved / est_capex_musd, 2) if est_capex_musd > 0 else 0.0

    return MitigationDelta(
        mitigation_key=mitigated_summary.mitigation_key,
        label=mitigated_summary.label,
        total_mwh_saved=total_saved,
        pct_mwh_reduction=pct_reduction,
        max_mwh_delta=round(baseline_summary.max_mwh_unserved - mitigated_summary.max_mwh_unserved, 2),
        cascades_prevented=baseline_summary.cascade_count - mitigated_summary.cascade_count,
        contingencies_improved=len(improved_list),
        new_zero_loss_contingencies=new_zero,
        max_people_saved=baseline_summary.max_people_affected - mitigated_summary.max_people_affected,
        est_capex_musd=est_capex_musd,
        mwh_saved_per_musd=mwh_per_musd,
        top_improved_contingencies=improved_list[:5],
    )


def build_contingency_catalog(
    scenario: ScenarioName,
    mode: SweepMode,
) -> list[ContingencySpec]:
    """Generate the canonical contingency list from the baseline grid topology."""
    base_net = build_moldova_grid(GridConfig(scenario=scenario))
    if mode == "n1":
        return generate_n1_contingencies(base_net, include_trafos=True)
    if mode == "n2_backbone":
        return generate_n2_contingencies(base_net, include_trafos=False, scope="backbone")
    if mode == "n1_and_n2_backbone":
        return generate_n1_contingencies(base_net, include_trafos=True) + generate_n2_contingencies(
            base_net, include_trafos=False, scope="backbone"
        )
    if mode == "n2_all":
        return generate_n2_contingencies(base_net, include_trafos=False, scope="all")
    if mode == "all":
        return generate_n1_contingencies(base_net, include_trafos=True) + generate_n2_contingencies(
            base_net, include_trafos=False, scope="all"
        )
    raise ValueError(f"Unsupported sweep mode: {mode}")


def compare_mitigations(
    scenario: ScenarioName = "mgres_offline",
    mode: SweepMode = "n1_and_n2_backbone",
    duration_hours: float = 4.0,
    thermal_limit_pct: float = 100.0,
    workers: int = 1,
    custom_contingencies: Sequence[ContingencySpec] | None = None,
    mitigation_keys: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Evaluate baseline vs. mitigations on an identical contingency catalog."""
    catalog = list(custom_contingencies) if custom_contingencies is not None else build_contingency_catalog(scenario, mode)
    keys = list(mitigation_keys) if mitigation_keys is not None else [
        "baseline",
        "vulcanesti_chisinau",
        "bess_60mwh",
        "balti_suceava",
        "vc_plus_bess",
    ]
    if "baseline" not in keys:
        keys.insert(0, "baseline")

    summaries: dict[str, ResilienceSummary] = {}
    results_by_key: dict[str, list[CascadeResult]] = {}

    for key in keys:
        if key not in MITIGATION_PRESETS:
            raise KeyError(f"Unknown mitigation preset: '{key}'")
        cfg = GridConfig(scenario=scenario, **MITIGATION_PRESETS[key])
        net = build_moldova_grid(cfg)
        res = run_sweep(
            net,
            contingencies=catalog,
            duration_hours=duration_hours,
            thermal_limit_pct=thermal_limit_pct,
            workers=workers,
        )
        results_by_key[key] = res
        summaries[key] = compute_resilience_summary(key, cfg, res)

    base_summary = summaries["baseline"]
    base_results = results_by_key["baseline"]

    deltas = [
        compute_mitigation_delta(
            baseline_summary=base_summary,
            baseline_results=base_results,
            mitigated_summary=summaries[key],
            mitigated_results=results_by_key[key],
            est_capex_musd=MITIGATION_CAPEX_MUSD.get(key, 0.0),
        )
        for key in keys
        if key != "baseline"
    ]
    deltas.sort(key=lambda d: d.total_mwh_saved, reverse=True)

    single_mitigations = [
        d for d in deltas if d.mitigation_key in ("vulcanesti_chisinau", "bess_60mwh", "balti_suceava")
    ]
    best_single = max(single_mitigations, key=lambda d: d.total_mwh_saved).mitigation_key if single_mitigations else None
    best_value = max(deltas, key=lambda d: d.mwh_saved_per_musd).mitigation_key if deltas else None

    top_baseline = [
        {
            "rank": idx,
            "contingency_id": r.contingency_id,
            "outage_elements": r.outage_elements,
            "mwh_unserved": r.mwh_unserved,
            "mw_shed_peak": r.mw_shed_peak,
            "cascade_depth": r.cascade_depth,
            "islands_formed": r.islands_formed,
            "people_affected": r.people_affected,
        }
        for idx, r in enumerate(base_results[:15], start=1)
    ]

    return {
        "scenario": scenario,
        "mode": mode if custom_contingencies is None else "custom_csv",
        "duration_hours": duration_hours,
        "contingency_count": len(catalog),
        "best_single_mitigation": best_single,
        "best_value_mitigation": best_value,
        "summaries": {k: asdict(v) for k, v in summaries.items()},
        "deltas": [asdict(d) for d in deltas],
        "top_baseline_outages": top_baseline,
    }
