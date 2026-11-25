"""N-1 / N-2 contingency generation, CSV loading, and parallel sweep runner."""

from __future__ import annotations

import csv
import itertools
import os
import re
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Sequence

import pandas as pd
import pandapower as pp

from src.engine.cascade import CascadeResult, simulate_contingency
from src.grid.moldova_network import GridConfig, build_moldova_grid

ContingencyKind = Literal["N-1", "N-2", "N-k"]
SweepScope = Literal["all", "backbone"]


@dataclass(frozen=True)
class ContingencySpec:
    """Definition of a single N-k contingency scenario."""

    contingency_id: str
    kind: ContingencyKind
    elements: tuple[str, ...]


def _is_backbone_line(name: str) -> bool:
    """Return True if a line belongs to the 400/330 kV backbone or RO/UA ties."""
    return name.endswith("_400") or name.endswith("_330") or name.startswith("L_RO_")


def generate_n1_contingencies(
    net: pp.pandapowerNet,
    include_trafos: bool = True,
) -> list[ContingencySpec]:
    """Generate all single-element (N-1) contingencies from active lines/trafos."""
    specs: list[ContingencySpec] = []
    line_names = sorted(net.line.loc[net.line["in_service"], "name"].astype(str).tolist())
    for name in line_names:
        specs.append(ContingencySpec(contingency_id=f"N1_{name}", kind="N-1", elements=(name,)))

    if include_trafos:
        trafo_names = sorted(net.trafo.loc[net.trafo["in_service"], "name"].astype(str).tolist())
        for name in trafo_names:
            specs.append(ContingencySpec(contingency_id=f"N1_{name}", kind="N-1", elements=(name,)))

    return specs


def generate_n2_contingencies(
    net: pp.pandapowerNet,
    include_trafos: bool = False,
    scope: SweepScope = "all",
) -> list[ContingencySpec]:
    """Generate unordered N-2 element pairs across active lines (and optionally trafos)."""
    line_names = sorted(net.line.loc[net.line["in_service"], "name"].astype(str).tolist())
    if scope == "backbone":
        pool = [name for name in line_names if _is_backbone_line(name)]
        if include_trafos:
            trafo_names = sorted(net.trafo.loc[net.trafo["in_service"], "name"].astype(str).tolist())
            pool.extend([t for t in trafo_names if "_400_" in t or "_330_" in t])
    elif scope == "all":
        pool = list(line_names)
        if include_trafos:
            trafo_names = sorted(net.trafo.loc[net.trafo["in_service"], "name"].astype(str).tolist())
            pool.extend(trafo_names)
    else:
        raise ValueError(f"Unknown N-2 scope: {scope}")

    specs: list[ContingencySpec] = []
    for idx, (e1, e2) in enumerate(itertools.combinations(pool, 2), start=1):
        specs.append(
            ContingencySpec(
                contingency_id=f"N2_{idx:04d}_{e1}__{e2}",
                kind="N-2",
                elements=(e1, e2),
            )
        )
    return specs


def _canonical_name_map(net: pp.pandapowerNet) -> dict[str, str]:
    """Build case-insensitive lookup of valid element names in ``net``."""
    names: list[str] = []
    for df in (net.line, net.trafo, net.sgen, net.bus):
        if len(df) > 0:
            names.extend(df["name"].astype(str).tolist())
    return {name.upper(): name for name in names}


def load_contingencies_csv(
    csv_path: str | Path,
    net: pp.pandapowerNet | None = None,
) -> list[ContingencySpec]:
    """Load N-1/N-2/N-k contingencies from a judge or user CSV file.

    Supported CSV column layouts (case-insensitive):
    1. ``contingency_id,element_1,element_2`` (also accepts ``element1/element2`` or
       ``line_1/line_2``; ``contingency_id`` and ``element_2`` are optional)
    2. ``contingency_id,elements`` where ``elements`` uses ``;``, ``|``, or ``+`` delimiters.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"Contingency CSV not found: {path}")

    canonical = _canonical_name_map(net) if net is not None else None
    specs: list[ContingencySpec] = []

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError(f"Empty or headerless CSV file: {path}")

        norm_fields = {f.strip().lower(): f for f in reader.fieldnames}
        id_col = norm_fields.get("contingency_id") or norm_fields.get("id")

        for row_num, raw_row in enumerate(reader, start=1):
            row = {k.strip().lower(): (v.strip() if v is not None else "") for k, v in raw_row.items() if k}

            raw_elements: list[str] = []
            if "elements" in row and row["elements"]:
                raw_elements = [part.strip() for part in re.split(r"[;|+]", row["elements"]) if part.strip()]
            else:
                for col in ("element_1", "element_2", "element_3", "element1", "element2", "line_1", "line_2"):
                    val = row.get(col, "")
                    if val:
                        raw_elements.append(val)

            if not raw_elements:
                continue

            resolved: list[str] = []
            for elem in raw_elements:
                if canonical is not None:
                    key = elem.upper()
                    if key not in canonical:
                        raise KeyError(f"Unknown grid element '{elem}' at row {row_num} of {path}")
                    resolved.append(canonical[key])
                else:
                    resolved.append(elem)

            cid = row.get(id_col.strip().lower(), "") if id_col else ""
            if not cid:
                cid = f"C_{row_num:03d}_" + "_".join(resolved)

            kind: ContingencyKind = "N-1" if len(resolved) == 1 else ("N-2" if len(resolved) == 2 else "N-k")
            specs.append(ContingencySpec(contingency_id=cid, kind=kind, elements=tuple(resolved)))

    if not specs:
        raise ValueError(f"No valid contingencies parsed from {path}")
    return specs


# ---------------------------------------------------------------------------
# Process-pool worker state (avoids pickling pandapowerNet across processes)
# ---------------------------------------------------------------------------
_WORKER_NET: pp.pandapowerNet | None = None
_WORKER_DURATION: float = 4.0
_WORKER_THERMAL_LIMIT: float = 100.0


def _init_worker(config_dict: dict, duration_hours: float, thermal_limit_pct: float) -> None:
    """Initialize a worker process with its own built pandapowerNet."""
    global _WORKER_NET, _WORKER_DURATION, _WORKER_THERMAL_LIMIT
    _WORKER_NET = build_moldova_grid(GridConfig(**config_dict))
    _WORKER_DURATION = duration_hours
    _WORKER_THERMAL_LIMIT = thermal_limit_pct


def _eval_chunk(specs: list[ContingencySpec]) -> list[CascadeResult]:
    """Evaluate a chunk of contingencies inside a worker process."""
    assert _WORKER_NET is not None
    out: list[CascadeResult] = []
    for spec in specs:
        out.append(
            simulate_contingency(
                _WORKER_NET,
                outage_elements=spec.elements,
                duration_hours=_WORKER_DURATION,
                thermal_limit_pct=_WORKER_THERMAL_LIMIT,
                contingency_id=spec.contingency_id,
            )
        )
    return out


def run_sweep(
    net: pp.pandapowerNet,
    contingencies: Sequence[ContingencySpec],
    duration_hours: float = 4.0,
    thermal_limit_pct: float = 100.0,
    workers: int = 1,
) -> list[CascadeResult]:
    """Run all contingencies and return results ranked by MWh unserved descending."""
    specs = list(contingencies)
    if not specs:
        return []

    if workers > 1 and len(specs) >= 8 and hasattr(net, "moldova_meta"):
        config_dict = dict(net.moldova_meta["config"])
        max_workers = min(workers, os.cpu_count() or workers, len(specs))
        chunk_size = max(1, (len(specs) + max_workers * 2 - 1) // (max_workers * 2))
        chunks = [specs[i : i + chunk_size] for i in range(0, len(specs), chunk_size)]

        results: list[CascadeResult] = []
        with ProcessPoolExecutor(
            max_workers=max_workers,
            initializer=_init_worker,
            initargs=(config_dict, duration_hours, thermal_limit_pct),
        ) as executor:
            for chunk_res in executor.map(_eval_chunk, chunks):
                results.extend(chunk_res)
    else:
        results = [
            simulate_contingency(
                net,
                outage_elements=spec.elements,
                duration_hours=duration_hours,
                thermal_limit_pct=thermal_limit_pct,
                contingency_id=spec.contingency_id,
            )
            for spec in specs
        ]

    results.sort(
        key=lambda r: (r.mwh_unserved, r.mw_shed_peak, r.cascade_depth, r.contingency_id),
        reverse=True,
    )
    return results


def results_to_dataframe(results: Sequence[CascadeResult]) -> pd.DataFrame:
    """Convert ranked :class:`CascadeResult` objects into a clean summary DataFrame."""
    rows = []
    for rank, res in enumerate(results, start=1):
        rows.append(
            {
                "rank": rank,
                "contingency_id": res.contingency_id,
                "outage_elements": ";".join(res.outage_elements),
                "mwh_unserved": res.mwh_unserved,
                "mw_shed_peak": res.mw_shed_peak,
                "served_load_mw": res.served_load_mw,
                "bess_dispatched_mwh": res.bess_dispatched_mwh,
                "cascade_depth": res.cascade_depth,
                "secondary_trips_count": len(res.secondary_trips),
                "islands_formed": res.islands_formed,
                "people_affected": res.people_affected,
                "blacked_out_buses_count": len(res.blacked_out_buses),
            }
        )
    return pd.DataFrame(rows)
