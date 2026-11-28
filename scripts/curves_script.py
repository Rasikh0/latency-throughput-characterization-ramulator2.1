"""Run Ramulator's refresh-enabled latency-throughput sweep and save the data to CSV.

Run from the ramulator2 folder:
    PYTHONPATH=python python3 save_curves.py              # all 11 standards
    PYTHONPATH=python python3 save_curves.py DDR4 HBM3    # only the ones you name

Settings are the same as tests/latency_throughput/test_full.py.

Output (in the results/ folder):
    <STANDARD>.csv  every point on every curve for that standard
    summary.csv     one row per standard (the numbers for your report table)
"""

import csv
import os
import sys

from tests.latency_throughput.testcases import STANDARDS
from tests.latency_throughput.utils.runner import run_sweep
from tests.latency_throughput.utils.spec import resolve_spec

READ_RATIOS = (100, 90, 80, 70, 60, 50)  # % reads in the background traffic
PROBE_REQUESTS = 10_000
WARMUP_CYCLES = 10_000
OUT_DIR = "results"

POINT_COLUMNS = [
    "standard", "read_ratio", "nop_counter", "throughput_GBps", "probe_latency_ns",
    "sim_time_us", "refresh_intervals", "read_reqs", "write_reqs",
    "row_hits", "row_misses", "row_conflicts",
]
SUMMARY_COLUMNS = [
    "standard", "tCK_ns", "nRP", "nRCD", "nCL",
    "expected_unloaded_latency_ns", "measured_unloaded_latency_ns",
    "theoretical_peak_GBps", "achievable_with_refresh_GBps", "measured_max_GBps",
    "knee_GBps_latency_over_2x_unloaded", "min_refresh_intervals_per_run",
]


def run_standard(name, cfg, read_ratios=READ_RATIOS):
    """Run one standard's sweep and return (point rows, summary row)."""
    spec = resolve_spec(cfg)
    raw = run_sweep(
        cfg,
        read_ratios=read_ratios,
        num_probe_requests=PROBE_REQUESTS,
        refresh_enabled=True,
        frontend_clock_ratio=cfg["frontend_clock_ratio"],
        warmup_cycles=WARMUP_CYCLES,
        latency_measure_mode="random-probe",
        latency_sample_count=PROBE_REQUESTS,
    )

    rows = []
    for (nop, rr), stats in raw.items():
        ctrl = stats["memory_system"]["controller"]
        if isinstance(ctrl, list):  # multi-channel configs return a list
            ctrl = ctrl[0]
        sim_time_ns = ctrl["cycles"] * spec.time_unit_ns
        rows.append({
            "standard": name,
            "read_ratio": rr,
            "nop_counter": nop,
            "throughput_GBps": round(ctrl["total_throughput_MBps"] / 1000, 3),
            "probe_latency_ns": round(stats["frontend"]["avg_probe_latency"] * spec.time_unit_ns, 2),
            "sim_time_us": round(sim_time_ns / 1000, 1),
            "refresh_intervals": round(sim_time_ns / (spec.nREFI * spec.tCK_ns), 1),
            "read_reqs": ctrl["num_read_reqs"],
            "write_reqs": ctrl["num_write_reqs"],
            "row_hits": ctrl["row_hits"],
            "row_misses": ctrl["row_misses"],
            "row_conflicts": ctrl["row_conflicts"],
        })
    # Lightest load first, matching the order of the built-in plots
    rows.sort(key=lambda r: (-r["read_ratio"], -r["nop_counter"]))

    reads_only = [r for r in rows if r["read_ratio"] == 100]
    unloaded = reads_only[0]["probe_latency_ns"]  # largest NOP = lightest load
    knee = next((r["throughput_GBps"] for r in reads_only
                 if r["probe_latency_ns"] > 2 * unloaded), None)

    summary = {
        "standard": name,
        "tCK_ns": round(spec.tCK_ns, 3),
        "nRP": spec.nRP,
        "nRCD": spec.nRCD,
        "nCL": spec.nCL,
        "expected_unloaded_latency_ns": round(spec.unloaded_latency_ns, 1),
        "measured_unloaded_latency_ns": unloaded,
        "theoretical_peak_GBps": round(spec.max_theoretical_throughput, 2),
        "achievable_with_refresh_GBps": round(spec.max_achievable_throughput, 2),
        "measured_max_GBps": max(r["throughput_GBps"] for r in reads_only),
        "knee_GBps_latency_over_2x_unloaded": knee,
        "min_refresh_intervals_per_run": min(r["refresh_intervals"] for r in rows),
    }
    return rows, summary


def write_csv(path, columns, rows):
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def update_summary(path, new_row):
    """Add or replace one standard's row, keeping rows from earlier runs."""
    rows = []
    if os.path.exists(path):
        with open(path, newline="") as f:
            rows = [r for r in csv.DictReader(f) if r["standard"] != new_row["standard"]]
    rows.append(new_row)
    rows.sort(key=lambda r: r["standard"])
    write_csv(path, SUMMARY_COLUMNS, rows)


def main():
    names = sys.argv[1:] or sorted(STANDARDS)
    unknown = [n for n in names if n not in STANDARDS]
    if unknown:
        sys.exit(f"Unknown standard(s): {unknown}. Choose from: {sorted(STANDARDS)}")

    os.makedirs(OUT_DIR, exist_ok=True)
    for name in names:
        print(f"=== {name} ===", flush=True)
        rows, summary = run_standard(name, STANDARDS[name])
        # Save after each standard so stopping early keeps finished results
        write_csv(os.path.join(OUT_DIR, f"{name}.csv"), POINT_COLUMNS, rows)
        update_summary(os.path.join(OUT_DIR, "summary.csv"), summary)
        print(f"Saved {OUT_DIR}/{name}.csv", flush=True)
    print(f"Done. Summary table: {OUT_DIR}/summary.csv")


if __name__ == "__main__":
    main()
