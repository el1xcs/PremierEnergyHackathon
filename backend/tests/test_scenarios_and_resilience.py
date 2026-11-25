"""Tests for N-1/N-2 scenario generation, CSV scoring, resilience deltas, and CLI."""

import subprocess
import sys
from pathlib import Path

import pandas as pd

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from src.engine.resilience import compare_mitigations
from src.engine.scenarios import (
    generate_n1_contingencies,
    generate_n2_contingencies,
    load_contingencies_csv,
)
from src.grid.moldova_network import GridConfig, build_moldova_grid


def test_contingency_generators_deterministic_and_unique() -> None:
    """N-1 and N-2 generators produce expected unique combinations."""
    net = build_moldova_grid(GridConfig(scenario="winter_peak"))
    n1 = generate_n1_contingencies(net, include_trafos=True)
    n2_backbone = generate_n2_contingencies(net, scope="backbone")
    n2_all = generate_n2_contingencies(net, scope="all")

    assert len(n1) == int(net.line["in_service"].sum() + net.trafo["in_service"].sum())
    assert len(n2_backbone) < len(n2_all)
    assert len({spec.contingency_id for spec in n2_all}) == len(n2_all)

    active_lines = int(net.line["in_service"].sum())
    assert len(n2_all) == active_lines * (active_lines - 1) // 2


def test_load_contingencies_csv_formats(tmp_path: Path) -> None:
    """CSV loader handles sample_n2.csv and semicolon-delimited element lists."""
    net = build_moldova_grid(GridConfig(scenario="mgres_offline"))
    sample_path = BACKEND_DIR / "data" / "sample_n2.csv"
    specs = load_contingencies_csv(sample_path, net=net)
    assert len(specs) == 18
    assert specs[0].kind == "N-1"
    assert specs[1].kind == "N-2"

    alt_csv = tmp_path / "alt.csv"
    alt_csv.write_text(
        "contingency_id,elements\n"
        "ALT_1,l_isaccea_vulcanesti_400\n"
        "ALT_2,L_VULCANESTI_MGRES_330;L_VULCANESTI_ARTSYZ_330\n",
        encoding="utf-8",
    )
    alt_specs = load_contingencies_csv(alt_csv, net=net)
    assert len(alt_specs) == 2
    assert alt_specs[0].elements == ("L_ISACCEA_VULCANESTI_400",)
    assert alt_specs[1].elements == ("L_VULCANESTI_MGRES_330", "L_VULCANESTI_ARTSYZ_330")


def test_compare_mitigations_on_sample_n2() -> None:
    """Vulcănești–Chișinău and 60 MWh BESS both reduce MWh unserved on sample_n2."""
    net = build_moldova_grid(GridConfig(scenario="mgres_offline"))
    sample_specs = load_contingencies_csv(BACKEND_DIR / "data" / "sample_n2.csv", net=net)

    report = compare_mitigations(
        scenario="mgres_offline",
        custom_contingencies=sample_specs,
        workers=1,
    )
    deltas = {d["mitigation_key"]: d for d in report["deltas"]}

    assert deltas["vulcanesti_chisinau"]["total_mwh_saved"] > 0.0
    assert deltas["vulcanesti_chisinau"]["cascades_prevented"] >= 1
    assert deltas["bess_60mwh"]["total_mwh_saved"] > 0.0
    assert deltas["vc_plus_bess"]["total_mwh_saved"] >= max(
        deltas["vulcanesti_chisinau"]["total_mwh_saved"],
        deltas["bess_60mwh"]["total_mwh_saved"],
    )


def test_cli_score_subcommand(tmp_path: Path) -> None:
    """CLI `score` writes ranked CSV output for all rows in sample_n2.csv."""
    out_csv = tmp_path / "scored_n2.csv"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "src.cli",
            "score",
            "--contingencies",
            str(BACKEND_DIR / "data" / "sample_n2.csv"),
            "--scenario",
            "mgres_offline",
            "--mitigation",
            "baseline",
            "--out",
            str(out_csv),
        ],
        cwd=str(BACKEND_DIR),
        capture_output=True,
        text=True,
        check=True,
    )
    assert out_csv.exists()
    df = pd.read_csv(out_csv)
    assert len(df) == 18
    assert (df["mwh_unserved"] >= 0.0).all()
    assert df["mwh_unserved"].is_monotonic_decreasing
    assert "Total MWh unserved" in proc.stdout
