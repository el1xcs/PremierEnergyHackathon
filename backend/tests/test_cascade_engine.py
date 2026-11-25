"""Tests for DC-flow cascade, islanding, load shedding, and BESS engine."""

import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from src.engine.cascade import simulate_contingency
from src.grid.moldova_network import GridConfig, build_moldova_grid


def test_n0_baseline_no_shed_no_cascade() -> None:
    """With no outages, N-0 delivers 100% of load with zero cascade waves."""
    net = build_moldova_grid(GridConfig(scenario="winter_peak"))
    res = simulate_contingency(net, outage_elements=[])
    assert res.mwh_unserved == 0.0
    assert res.mw_shed_peak == 0.0
    assert res.cascade_depth == 0
    assert res.islands_formed == 1
    assert res.people_affected == 0
    assert res.islanded_buses == []


def test_unknown_element_raises_and_input_net_unmutated() -> None:
    """Unknown outage name raises KeyError and input network remains untouched."""
    net = build_moldova_grid(GridConfig(scenario="winter_peak"))
    active_before = net.line["in_service"].copy()

    with pytest.raises(KeyError):
        simulate_contingency(net, ["NON_EXISTENT_LINE_999"])

    simulate_contingency(net, ["L_ISACCEA_VULCANESTI_400"])
    assert (net.line["in_service"] == active_before).all()


def test_southern_n2_triggers_cascade_and_vulcanesti_chisinau_prevents_it() -> None:
    """Southern 330 kV N-2 cascades via 110 kV lines unless 400 kV V-C is online."""
    outage = ["L_VULCANESTI_MGRES_330", "L_VULCANESTI_ARTSYZ_330"]

    net_base = build_moldova_grid(GridConfig(scenario="mgres_offline", vulcanesti_chisinau=False))
    res_base = simulate_contingency(net_base, outage)

    net_vc = build_moldova_grid(GridConfig(scenario="mgres_offline", vulcanesti_chisinau=True))
    res_vc = simulate_contingency(net_vc, outage)

    assert res_base.cascade_depth >= 1
    assert len(res_base.secondary_trips) >= 1
    assert res_base.mwh_unserved > 0.0
    assert res_base.people_affected > 0

    assert res_vc.cascade_depth == 0
    assert res_vc.mwh_unserved == 0.0
    assert res_vc.mwh_unserved < res_base.mwh_unserved


def test_60mwh_bess_reduces_unserved_energy_under_import_loss() -> None:
    """60 MWh BESS discharges into an islanded deficit grid and reduces MWh unserved."""
    outage = ["L_ISACCEA_VULCANESTI_400", "L_BALTI_NOVODNISTROVSK_330"]

    net_no_bess = build_moldova_grid(GridConfig(scenario="mgres_offline", bess_60mwh=False))
    res_no_bess = simulate_contingency(net_no_bess, outage, duration_hours=4.0)

    net_bess = build_moldova_grid(GridConfig(scenario="mgres_offline", bess_60mwh=True))
    res_bess = simulate_contingency(net_bess, outage, duration_hours=4.0)

    assert res_no_bess.mwh_unserved > 0.0
    assert res_bess.bess_dispatched_mw > 0.0
    assert 0.0 < res_bess.bess_dispatched_mwh <= 60.0
    assert res_bess.mwh_unserved < res_no_bess.mwh_unserved
    assert abs((res_no_bess.mwh_unserved - res_bess.mwh_unserved) - res_bess.bess_dispatched_mwh) < 1.0
