"""DC-flow cascade, electrical islanding, load shedding, and BESS dispatch engine."""

from __future__ import annotations

import copy
from dataclasses import asdict, dataclass, field
from typing import Any, Literal, Sequence

import networkx as nx
import numpy as np
import pandapower as pp

ElementType = Literal["line", "trafo"]


@dataclass(frozen=True)
class OverloadEvent:
    """Single element exceeding its thermal rating in a cascade wave."""

    name: str
    element_type: ElementType
    loading_percent: float
    p_mw: float


@dataclass(frozen=True)
class CascadeWave:
    """Snapshot of one iteration of the DC-flow cascade loop."""

    wave: int
    tripped_elements: list[str]
    overloaded_elements: list[OverloadEvent]
    islands_count: int
    mw_shed_total: float
    bess_dispatch_mw: float


@dataclass
class CascadeResult:
    """Complete result of simulating one N-k contingency on the Moldova grid."""

    contingency_id: str
    outage_elements: list[str]
    duration_hours: float
    initial_load_mw: float
    served_load_mw: float
    mw_shed_peak: float
    mwh_unserved: float
    bess_dispatched_mw: float
    bess_dispatched_mwh: float
    cascade_depth: int
    secondary_trips: list[str]
    islands_formed: int
    islanded_buses: list[str]
    blacked_out_buses: list[str]
    bus_shed_mw: dict[str, float]
    bus_shed_fraction: dict[str, float]
    people_affected: int
    final_line_loadings: dict[str, float]
    waves: list[CascadeWave] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize result into a JSON-friendly dictionary."""
        data = asdict(self)
        return data


def _build_active_graph(net: pp.pandapowerNet) -> nx.Graph:
    """Build an undirected graph of active buses linked by active lines and trafos."""
    graph = nx.Graph()
    active_buses = net.bus[net.bus["in_service"]].index.tolist()
    graph.add_nodes_from(active_buses)

    active_lines = net.line[net.line["in_service"]]
    for _, line in active_lines.iterrows():
        u, v = int(line["from_bus"]), int(line["to_bus"])
        if u in graph and v in graph:
            graph.add_edge(u, v)

    active_trafos = net.trafo[net.trafo["in_service"]]
    for _, trafo in active_trafos.iterrows():
        u, v = int(trafo["hv_bus"]), int(trafo["lv_bus"])
        if u in graph and v in graph:
            graph.add_edge(u, v)

    return graph


def _apply_initial_outages(work_net: pp.pandapowerNet, outage_elements: Sequence[str]) -> None:
    """Take requested lines, transformers, generators, or buses out of service."""
    line_names = set(work_net.line["name"].astype(str))
    trafo_names = set(work_net.trafo["name"].astype(str))
    sgen_names = set(work_net.sgen["name"].astype(str))
    bus_names = set(work_net.bus["name"].astype(str))

    for elem in outage_elements:
        if elem in line_names:
            work_net.line.loc[work_net.line["name"] == elem, "in_service"] = False
        elif elem in trafo_names:
            work_net.trafo.loc[work_net.trafo["name"] == elem, "in_service"] = False
        elif elem in sgen_names:
            work_net.sgen.loc[work_net.sgen["name"] == elem, "in_service"] = False
        elif elem in bus_names:
            work_net.bus.loc[work_net.bus["name"] == elem, "in_service"] = False
        else:
            raise KeyError(f"Unknown grid element in contingency: '{elem}'")


def _scale_column(df: Any, indices: list[int], col: str, target_total: float) -> None:
    """Proportionally scale ``df.loc[indices, col]`` to sum to ``target_total``."""
    if not indices:
        return
    current = float(df.loc[indices, col].sum())
    if current <= 1e-9:
        return
    factor = max(0.0, target_total / current)
    df.loc[indices, col] = df.loc[indices, col] * factor


def _ramp_dispatchable_sgen(
    work_net: pp.pandapowerNet,
    sgen_indices: list[int],
    needed_extra_mw: float,
) -> float:
    """Ramp domestic dispatchable generators up to ``max_p_mw``; return MW added."""
    if needed_extra_mw <= 1e-9 or not sgen_indices:
        return 0.0

    disp_indices: list[int] = []
    headrooms: list[float] = []
    for idx in sgen_indices:
        name = str(work_net.sgen.loc[idx, "name"])
        # Only domestic thermal/hydro generators have upward cascade reserve;
        # intermittent RES and scheduled cross-border IMP_ ties stay capped at baseline.
        if name.startswith("GEN_") and not name.startswith("GEN_RES_"):
            p_now = float(work_net.sgen.loc[idx, "p_mw"])
            p_max = float(work_net.sgen.loc[idx, "max_p_mw"])
            hr = max(0.0, p_max - p_now)
            if hr > 1e-9:
                disp_indices.append(idx)
                headrooms.append(hr)

    total_headroom = sum(headrooms)
    if total_headroom <= 1e-9:
        return 0.0

    added = min(needed_extra_mw, total_headroom)
    ratio = added / total_headroom
    for idx, hr in zip(disp_indices, headrooms):
        work_net.sgen.loc[idx, "p_mw"] = float(work_net.sgen.loc[idx, "p_mw"]) + hr * ratio
    return added


def _collect_overloads(
    work_net: pp.pandapowerNet,
    thermal_limit_pct: float,
) -> list[OverloadEvent]:
    """Return active lines and transformers exceeding ``thermal_limit_pct``."""
    overloads: list[OverloadEvent] = []

    active_lines = work_net.line[work_net.line["in_service"]]
    for idx, row in active_lines.iterrows():
        loading = float(work_net.res_line.loc[idx, "loading_percent"])
        if np.isfinite(loading) and loading > thermal_limit_pct:
            p_mw = float(work_net.res_line.loc[idx, "p_from_mw"])
            overloads.append(OverloadEvent(str(row["name"]), "line", round(loading, 2), round(p_mw, 2)))

    active_trafos = work_net.trafo[work_net.trafo["in_service"]]
    for idx, row in active_trafos.iterrows():
        loading = float(work_net.res_trafo.loc[idx, "loading_percent"])
        if np.isfinite(loading) and loading > thermal_limit_pct:
            p_mw = float(work_net.res_trafo.loc[idx, "p_hv_mw"])
            overloads.append(OverloadEvent(str(row["name"]), "trafo", round(loading, 2), round(p_mw, 2)))

    overloads.sort(key=lambda ev: ev.loading_percent, reverse=True)
    return overloads


def simulate_contingency(
    net: pp.pandapowerNet,
    outage_elements: Sequence[str],
    duration_hours: float = 4.0,
    thermal_limit_pct: float = 100.0,
    max_waves: int = 12,
    contingency_id: str | None = None,
) -> CascadeResult:
    """Simulate an N-k outage with DC power-flow cascading and electrical islanding.

    Args:
        net: Base ``pandapowerNet`` produced by :func:`build_moldova_grid`.
        outage_elements: Element names (lines, transformers, generators, or buses)
            taken out of service at Wave 0.
        duration_hours: Duration of the contingency window used to convert
            MW shed into MWh unserved (default 4.0 hours).
        thermal_limit_pct: Thermal tripping threshold in percent (default 100.0%).
        max_waves: Maximum number of cascading overload iterations.
        contingency_id: Optional label for the contingency.

    Returns:
        :class:`CascadeResult` containing unserved energy, cascade wave trace,
        islanded/blacked-out buses, BESS contribution, and affected population.
    """
    outage_list = list(outage_elements)
    cid = contingency_id or (" + ".join(outage_list) if outage_list else "N-0_BASELINE")

    work_net = copy.deepcopy(net)

    # Snapshot initial active loads and generation before any outages
    base_load_p = work_net.load["p_mw"].copy()
    base_sgen_p = work_net.sgen["p_mw"].copy()
    initial_load_mw = float(base_load_p[work_net.load["in_service"]].sum())
    base_bus_in_service = work_net.bus["in_service"].copy()
    base_ext_grid = work_net.ext_grid.iloc[:1].copy()

    bus_idx_by_name: dict[str, int] = {
        str(name): int(idx) for idx, name in work_net.bus["name"].items()
    }
    slack_bus_idx = bus_idx_by_name.get("RO_ISACCEA_400")
    slack_max_p_mw = float(getattr(work_net, "moldova_meta", {}).get("slack_max_p_mw", 800.0))

    # Apply Wave 0 outages
    _apply_initial_outages(work_net, outage_list)

    # Track elements tripped in Wave 0 vs secondary cascade waves
    wave_tripped: list[str] = list(outage_list)
    secondary_trips: list[str] = []
    waves: list[CascadeWave] = []
    bess_dispatched_mw = 0.0
    bess_max_e_mwh = float(work_net.storage["max_e_mwh"].sum()) if len(work_net.storage) else 0.0

    for wave_num in range(max_waves + 1):
        # Restore per-wave active-bus baseline before re-evaluating island balance
        work_net.bus["in_service"] = base_bus_in_service.copy()
        for elem in outage_list:
            if elem in bus_idx_by_name:
                work_net.bus.loc[bus_idx_by_name[elem], "in_service"] = False

        work_net.load["p_mw"] = base_load_p.copy()
        work_net.sgen["p_mw"] = base_sgen_p.copy()
        if len(work_net.storage) > 0:
            work_net.storage["p_mw"] = 0.0

        # Reset ext_grid to only the primary slack (if its bus is active)
        work_net.ext_grid = base_ext_grid.iloc[0:0].copy()
        if slack_bus_idx is not None and bool(work_net.bus.loc[slack_bus_idx, "in_service"]):
            work_net.ext_grid = base_ext_grid.copy()

        graph = _build_active_graph(work_net)
        components = [sorted(list(comp)) for comp in nx.connected_components(graph)]

        wave_bess_mw = 0.0
        energized_components: list[set[int]] = []

        for comp_buses in components:
            comp_set = set(comp_buses)
            has_slack = slack_bus_idx is not None and slack_bus_idx in comp_set

            load_indices = work_net.load[
                work_net.load["in_service"] & work_net.load["bus"].isin(comp_set)
            ].index.tolist()
            sgen_indices = work_net.sgen[
                work_net.sgen["in_service"] & work_net.sgen["bus"].isin(comp_set)
            ].index.tolist()
            storage_indices = (
                work_net.storage[
                    work_net.storage["in_service"] & work_net.storage["bus"].isin(comp_set)
                ].index.tolist()
                if len(work_net.storage) > 0
                else []
            )

            island_load = float(work_net.load.loc[load_indices, "p_mw"].sum()) if load_indices else 0.0
            island_sgen = float(work_net.sgen.loc[sgen_indices, "p_mw"].sum()) if sgen_indices else 0.0
            island_bess_cap = (
                float(work_net.storage.loc[storage_indices, "max_p_mw"].sum())
                if storage_indices
                else 0.0
            )

            # Dead / unpowered island check
            if not has_slack and island_load > 1e-6 and island_sgen <= 1e-6 and island_bess_cap <= 1e-6:
                work_net.load.loc[load_indices, "p_mw"] = 0.0
                work_net.bus.loc[comp_buses, "in_service"] = False
                continue

            if not has_slack and island_load <= 1e-6 and island_sgen <= 1e-6:
                work_net.bus.loc[comp_buses, "in_service"] = False
                continue

            if has_slack:
                needed_from_slack = island_load - island_sgen
                if needed_from_slack > slack_max_p_mw:
                    shortfall = needed_from_slack - slack_max_p_mw
                    ramped = _ramp_dispatchable_sgen(work_net, sgen_indices, shortfall)
                    shortfall -= ramped
                    if shortfall > 1e-6 and island_bess_cap > 1e-6:
                        discharge = min(shortfall, island_bess_cap)
                        ratio = discharge / island_bess_cap
                        for st_idx in storage_indices:
                            st_cap = float(work_net.storage.loc[st_idx, "max_p_mw"])
                            work_net.storage.loc[st_idx, "p_mw"] = -(st_cap * ratio)
                        wave_bess_mw += discharge
                        shortfall -= discharge
                    if shortfall > 1e-6 and load_indices:
                        _scale_column(work_net.load, load_indices, "p_mw", island_load - shortfall)
                elif needed_from_slack < -slack_max_p_mw and sgen_indices:
                    _scale_column(work_net.sgen, sgen_indices, "p_mw", island_load + slack_max_p_mw)
                energized_components.append(comp_set)
            else:
                # Isolated island without ENTSO-E Isaccea slack
                if island_load > island_sgen:
                    deficit = island_load - island_sgen
                    ramped = _ramp_dispatchable_sgen(work_net, sgen_indices, deficit)
                    deficit -= ramped
                    if deficit > 1e-6 and island_bess_cap > 1e-6:
                        discharge = min(deficit, island_bess_cap)
                        ratio = discharge / island_bess_cap
                        for st_idx in storage_indices:
                            st_cap = float(work_net.storage.loc[st_idx, "max_p_mw"])
                            work_net.storage.loc[st_idx, "p_mw"] = -(st_cap * ratio)
                        wave_bess_mw += discharge
                        deficit -= discharge
                    if deficit > 1e-6 and load_indices:
                        _scale_column(work_net.load, load_indices, "p_mw", max(0.0, island_load - deficit))
                elif island_sgen > island_load and sgen_indices:
                    _scale_column(work_net.sgen, sgen_indices, "p_mw", island_load)

                # Assign a temporary reference slack bus to this energized island
                ref_bus = comp_buses[0]
                if sgen_indices:
                    best_sgen = max(sgen_indices, key=lambda idx: float(work_net.sgen.loc[idx, "p_mw"]))
                    ref_bus = int(work_net.sgen.loc[best_sgen, "bus"])
                elif storage_indices:
                    ref_bus = int(work_net.storage.loc[storage_indices[0], "bus"])
                pp.create_ext_grid(work_net, bus=ref_bus, vm_pu=1.0, name=f"TEMP_SLACK_{ref_bus}")
                energized_components.append(comp_set)

        # Solve DC power flow across all energized islands
        overloads: list[OverloadEvent] = []
        has_energized = len(work_net.ext_grid) > 0
        if has_energized:
            try:
                pp.rundcpp(work_net, numba=False)
                overloads = _collect_overloads(work_net, thermal_limit_pct)
            except Exception:
                # If DC power flow fails to converge due to a degenerate island, shed remaining load
                work_net.load["p_mw"] = 0.0
                overloads = []

        served_now = float(work_net.load.loc[work_net.load["in_service"], "p_mw"].sum())
        mw_shed_now = max(0.0, initial_load_mw - served_now)
        bess_dispatched_mw = wave_bess_mw

        waves.append(
            CascadeWave(
                wave=wave_num,
                tripped_elements=list(wave_tripped),
                overloaded_elements=overloads,
                islands_count=len(components),
                mw_shed_total=round(mw_shed_now, 2),
                bess_dispatch_mw=round(wave_bess_mw, 2),
            )
        )

        if not overloads or wave_num == max_waves:
            break

        # Trip overloaded elements for the next cascade wave
        next_tripped: list[str] = []
        for ev in overloads:
            if ev.element_type == "line":
                work_net.line.loc[work_net.line["name"] == ev.name, "in_service"] = False
            else:
                work_net.trafo.loc[work_net.trafo["name"] == ev.name, "in_service"] = False
            next_tripped.append(ev.name)
            secondary_trips.append(ev.name)
        wave_tripped = next_tripped

    # Final load, energy, island, and population accounting
    served_load_mw = float(work_net.load.loc[work_net.load["in_service"], "p_mw"].sum())
    mw_shed_steady = max(0.0, initial_load_mw - served_load_mw)

    if bess_dispatched_mw > 1e-6 and bess_max_e_mwh > 1e-6:
        bess_active_hours = min(duration_hours, bess_max_e_mwh / bess_dispatched_mw)
        bess_dispatched_mwh = bess_dispatched_mw * bess_active_hours
        post_bess_shed_mw = min(initial_load_mw, mw_shed_steady + bess_dispatched_mw)
        mwh_unserved = (
            mw_shed_steady * bess_active_hours
            + post_bess_shed_mw * (duration_hours - bess_active_hours)
        )
    else:
        bess_dispatched_mwh = 0.0
        post_bess_shed_mw = mw_shed_steady
        mwh_unserved = mw_shed_steady * duration_hours

    bus_shed_mw: dict[str, float] = {}
    bus_shed_fraction: dict[str, float] = {}
    blacked_out_buses: list[str] = []
    people_affected = 0

    for idx, load_row in work_net.load.iterrows():
        b_idx = int(load_row["bus"])
        b_name = str(work_net.bus.loc[b_idx, "name"])
        base_p = float(base_load_p.loc[idx])
        served_p = float(load_row["p_mw"]) if bool(load_row["in_service"]) else 0.0
        shed_p = max(0.0, base_p - served_p)
        frac = min(1.0, shed_p / base_p) if base_p > 1e-6 else 0.0

        bus_shed_mw[b_name] = round(shed_p, 2)
        bus_shed_fraction[b_name] = round(frac, 4)
        if frac >= 0.99:
            blacked_out_buses.append(b_name)

        if str(work_net.bus.loc[b_idx, "country"]) == "MD":
            pop = int(work_net.bus.loc[b_idx, "population_est"])
            people_affected += int(round(pop * frac))

    # Determine final islanded Moldovan buses (active in base grid, not connected to RO_ISACCEA_400)
    final_graph = _build_active_graph(work_net)
    final_components = list(nx.connected_components(final_graph))
    slack_component: set[int] = set()
    if slack_bus_idx is not None and slack_bus_idx in final_graph:
        slack_component = nx.node_connected_component(final_graph, slack_bus_idx)

    islanded_buses: list[str] = []
    for b_idx, is_active in base_bus_in_service.items():
        if bool(is_active) and str(work_net.bus.loc[b_idx, "country"]) == "MD":
            if int(b_idx) not in slack_component:
                islanded_buses.append(str(work_net.bus.loc[b_idx, "name"]))

    final_line_loadings: dict[str, float] = {}
    for l_idx, l_row in work_net.line.iterrows():
        l_name = str(l_row["name"])
        if bool(l_row["in_service"]) and l_idx in work_net.res_line.index:
            val = float(work_net.res_line.loc[l_idx, "loading_percent"])
            final_line_loadings[l_name] = round(val, 2) if np.isfinite(val) else 0.0
        else:
            final_line_loadings[l_name] = 0.0

    return CascadeResult(
        contingency_id=cid,
        outage_elements=outage_list,
        duration_hours=duration_hours,
        initial_load_mw=round(initial_load_mw, 2),
        served_load_mw=round(served_load_mw, 2),
        mw_shed_peak=round(post_bess_shed_mw, 2),
        mwh_unserved=round(mwh_unserved, 2),
        bess_dispatched_mw=round(bess_dispatched_mw, 2),
        bess_dispatched_mwh=round(bess_dispatched_mwh, 2),
        cascade_depth=max(0, len(waves) - 1),
        secondary_trips=secondary_trips,
        islands_formed=max(1, len(final_components)),
        islanded_buses=sorted(islanded_buses),
        blacked_out_buses=sorted(blacked_out_buses),
        bus_shed_mw=bus_shed_mw,
        bus_shed_fraction=bus_shed_fraction,
        people_affected=people_affected,
        final_line_loadings=final_line_loadings,
        waves=waves,
    )
