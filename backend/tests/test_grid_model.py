"""Verification tests for the 36-bus Moldova pandapower transmission model."""

import sys
from pathlib import Path

import networkx as nx
import pandapower as pp
import pandapower.topology as top

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from src.grid.moldova_network import (
    BUS_SPECS,
    GridConfig,
    build_moldova_grid,
    summarize_base_case,
)


def test_bus_count_and_load_weights() -> None:
    """Grid has 20-40 buses and regional load weights sum to 1.0."""
    net = build_moldova_grid(GridConfig())
    assert 20 <= len(net.bus) <= 40
    assert 20 <= int(net.bus["in_service"].sum()) <= 40
    total_weight = sum(spec.load_weight for spec in BUS_SPECS)
    assert abs(total_weight - 1.0) < 1e-6


def test_active_topology_connected_and_voltage_matched() -> None:
    """Every active line connects buses of identical nominal voltage and forms one island."""
    for cfg in (
        GridConfig(scenario="winter_peak"),
        GridConfig(scenario="winter_peak", vulcanesti_chisinau=True, balti_suceava=True),
        GridConfig(scenario="mgres_offline", vulcanesti_chisinau=True),
    ):
        net = build_moldova_grid(cfg)
        active_lines = net.line[net.line["in_service"]]
        for _, line in active_lines.iterrows():
            v_from = net.bus.loc[line["from_bus"], "vn_kv"]
            v_to = net.bus.loc[line["to_bus"], "vn_kv"]
            assert v_from == v_to, f"Voltage mismatch on {line['name']}"

        mg = top.create_nxgraph(net, respect_switches=True, include_out_of_service=False)
        active_bus_ids = set(net.bus[net.bus["in_service"]].index)
        components = [c for c in nx.connected_components(mg) if c & active_bus_ids]
        assert len(components) == 1, f"Expected 1 connected component, got {len(components)}"


def test_dc_power_flow_converges_without_overloads() -> None:
    """N-0 DC power flow converges cleanly with < 95% line loading across presets."""
    for scenario in ("winter_peak", "summer_normal", "mgres_offline"):
        summary = summarize_base_case(GridConfig(scenario=scenario))
        assert summary["max_line_loading_pct"] < 95.0, f"Overload in {scenario}: {summary}"
        assert summary["max_trafo_loading_pct"] < 95.0, f"Trafo overload in {scenario}: {summary}"


def test_vulcanesti_chisinau_relieves_mgres_corridor() -> None:
    """Adding 400 kV Vulcănești–Chișinău bypasses MGRES and reduces 330 kV loading."""
    base = summarize_base_case(GridConfig(scenario="mgres_offline", vulcanesti_chisinau=False))
    with_vc = summarize_base_case(GridConfig(scenario="mgres_offline", vulcanesti_chisinau=True))

    net_vc = build_moldova_grid(GridConfig(scenario="mgres_offline", vulcanesti_chisinau=True))
    vc_line = net_vc.line[net_vc.line["name"] == "L_VULCANESTI_CHISINAU_400"].iloc[0]
    assert bool(vc_line["in_service"]) is True
    assert with_vc["mgres_chisinau_loading_pct"] < base["mgres_chisinau_loading_pct"]


def test_bess_60mwh_toggle() -> None:
    """Enabling bess_60mwh adds the 30 MW / 60 MWh storage element at Strășeni."""
    net_off = build_moldova_grid(GridConfig(bess_60mwh=False))
    net_on = build_moldova_grid(GridConfig(bess_60mwh=True))

    assert len(net_off.storage) == 0
    assert len(net_on.storage) == 1
    bess = net_on.storage.iloc[0]
    assert bess["name"] == "BESS_RADENI_60MWH"
    assert float(bess["max_e_mwh"]) == 60.0
    assert float(bess["max_p_mw"]) == 30.0
