"""Judge-ready CLI for scoring hidden N-2 files and running mitigation sweeps."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Sequence

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from src.engine.resilience import MITIGATION_PRESETS, compare_mitigations
from src.engine.scenarios import load_contingencies_csv, results_to_dataframe, run_sweep
from src.grid.moldova_network import GridConfig, build_moldova_grid


def _cmd_score(args: argparse.Namespace) -> int:
    t0 = time.perf_counter()
    if args.mitigation not in MITIGATION_PRESETS:
        raise SystemExit(f"Unknown mitigation '{args.mitigation}'. Choose from: {list(MITIGATION_PRESETS)}")

    cfg = GridConfig(scenario=args.scenario, **MITIGATION_PRESETS[args.mitigation])
    net = build_moldova_grid(cfg)
    contingencies = load_contingencies_csv(args.contingencies, net=net)
    results = run_sweep(
        net,
        contingencies=contingencies,
        duration_hours=args.duration,
        thermal_limit_pct=args.thermal_limit,
        workers=args.workers,
    )
    df = results_to_dataframe(results)

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out_path, index=False)
        print(f"Saved {len(df)} scored contingencies to {out_path}")

    elapsed = time.perf_counter() - t0
    print(f"\nScenario={args.scenario} | Mitigation={args.mitigation} | Count={len(df)} | Elapsed={elapsed:.2f}s")
    print(f"Total MWh unserved: {df['mwh_unserved'].sum():.2f} | Max MWh unserved: {df['mwh_unserved'].max():.2f}")
    print("\nTop contingencies by MWh unserved:")
    print(df.head(10).to_string(index=False))
    return 0


def _cmd_sweep(args: argparse.Namespace) -> int:
    t0 = time.perf_counter()
    report = compare_mitigations(
        scenario=args.scenario,
        mode=args.mode,
        duration_hours=args.duration,
        thermal_limit_pct=args.thermal_limit,
        workers=args.workers,
    )
    elapsed = time.perf_counter() - t0

    if args.out_dir:
        out_dir = Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        json_path = out_dir / "resilience_comparison.json"
        json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

        base_cfg = GridConfig(scenario=args.scenario)
        base_net = build_moldova_grid(base_cfg)
        from src.engine.resilience import build_contingency_catalog

        catalog = build_contingency_catalog(args.scenario, args.mode)
        base_res = run_sweep(
            base_net,
            catalog,
            duration_hours=args.duration,
            thermal_limit_pct=args.thermal_limit,
            workers=args.workers,
        )
        csv_path = out_dir / "ranked_baseline_outages.csv"
        results_to_dataframe(base_res).to_csv(csv_path, index=False)
        print(f"Saved comparison JSON to {json_path} and ranked CSV to {csv_path}")

    print(
        f"\nSweep complete: scenario={report['scenario']} | mode={report['mode']} | "
        f"contingencies={report['contingency_count']} | elapsed={elapsed:.2f}s"
    )
    print(
        f"Best single investment: {report['best_single_mitigation']} | "
        f"Best MWh/$M value: {report['best_value_mitigation']}\n"
    )
    print("Resilience-Curve Delta vs Baseline:")
    header = f"{'Mitigation':<36} {'Saved MWh':>11} {'Red %':>8} {'Cascades Prev':>14} {'MWh/$M':>9}"
    print(header)
    print("-" * len(header))
    for d in report["deltas"]:
        print(
            f"{d['label']:<36} {d['total_mwh_saved']:>11.2f} {d['pct_mwh_reduction']:>7.2f}% "
            f"{d['cascades_prevented']:>14d} {d['mwh_saved_per_musd']:>9.2f}"
        )

    print("\nTop 10 Worst Baseline Contingencies:")
    for row in report["top_baseline_outages"][:10]:
        print(
            f"  #{row['rank']:>2d} {row['contingency_id']:<48} "
            f"MWh={row['mwh_unserved']:>7.2f}  MW_shed={row['mw_shed_peak']:>6.2f}  "
            f"cascades={row['cascade_depth']}  islands={row['islands_formed']}"
        )
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(description="Moldova Grid N-k Cascade Simulator CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    score_p = sub.add_parser("score", help="Score a CSV file of N-1/N-2 contingencies")
    score_p.add_argument("--contingencies", required=True, help="Path to input contingencies CSV")
    score_p.add_argument("--scenario", default="mgres_offline", choices=["winter_peak", "summer_normal", "mgres_offline"])
    score_p.add_argument("--mitigation", default="baseline", choices=list(MITIGATION_PRESETS.keys()))
    score_p.add_argument("--duration", type=float, default=4.0, help="Contingency window in hours")
    score_p.add_argument("--thermal-limit", type=float, default=100.0, help="Thermal trip threshold (%)")
    score_p.add_argument("--workers", type=int, default=1, help="Parallel worker processes")
    score_p.add_argument("--out", default=None, help="Optional output CSV path")
    score_p.set_defaults(func=_cmd_score)

    sweep_p = sub.add_parser("sweep", help="Run exhaustive N-1/N-2 sweep and mitigation deltas")
    sweep_p.add_argument("--scenario", default="mgres_offline", choices=["winter_peak", "summer_normal", "mgres_offline"])
    sweep_p.add_argument("--mode", default="n1_and_n2_backbone", choices=["n1", "n2_backbone", "n1_and_n2_backbone", "n2_all", "all"])
    sweep_p.add_argument("--duration", type=float, default=4.0, help="Contingency window in hours")
    sweep_p.add_argument("--thermal-limit", type=float, default=100.0, help="Thermal trip threshold (%)")
    sweep_p.add_argument("--workers", type=int, default=4, help="Parallel worker processes")
    sweep_p.add_argument("--out-dir", default=None, help="Optional directory for JSON/CSV artifacts")
    sweep_p.set_defaults(func=_cmd_sweep)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
