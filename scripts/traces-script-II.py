"""Run the diagnostic traces (READ-1, READ-N, Copy) on every DRAM standard and save the stats.

Run from the ramulator2 folder, after `python3 make_traces.py`:
    PYTHONPATH=python python3 run_traces.py              # all 11 standards
    PYTHONPATH=python python3 run_traces.py DDR4 HBM3    # only the ones you name

Each standard uses the same DRAM preset, controller and scheduler as its file in
tests/latency_throughput/testcases/, with refresh on (all-bank) and the
RoBaRaCoCh address mapper (needed because the traces use flat addresses).

Output: results/traces.csv, one row per (standard, trace).
"""

import csv
import os
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed

from tests.latency_throughput.testcases import STANDARDS
from tests.latency_throughput.utils.spec import resolve_spec

TRACE_DIR = "traces"
TRACES = ["read1", "readN_1", "readN_4", "readN_16", "copy"]
OUT_FILE = os.path.join("results", "traces.csv")
MAX_WORKERS = 4  # simulations run at the same time

COLUMNS = [
    "standard", "trace", "bytes_per_request", "cycles", "sim_time_us", "refresh_intervals",
    "read_reqs", "write_reqs", "avg_read_latency_ns",
    "read_GBps", "write_GBps", "total_GBps", "theoretical_peak_GBps", "percent_of_peak",
    "row_hits", "row_misses", "row_conflicts", "row_hit_rate",
    "avg_read_queue_len", "avg_write_queue_len",
]


def run_one(name, trace):
    """Simulate one trace on one standard and return a row of results."""
    import ramulator

    cfg = STANDARDS[name]
    spec = resolve_spec(cfg)

    frontend = ramulator.frontend.LoadStoreTrace(
        clock_ratio=cfg["frontend_clock_ratio"],
        path=os.path.join(TRACE_DIR, f"{trace}.trace"),
    )
    dram = getattr(ramulator.dram, cfg["dram_class"])(
        org_preset=cfg["org_preset"], timing_preset=cfg["timing_preset"]
    )
    ctrl = getattr(ramulator.controller, cfg["controller_class"])(
        dram=dram,
        scheduler=getattr(ramulator.scheduler, cfg.get("scheduler_class", "FRFCFS"))(),
        row_policy=ramulator.row_policy.Open(),
        addr_mapper=ramulator.addr_mapper.RoBaRaCoCh(),
        refresh_manager=ramulator.refresh_manager.AllBank(),
        **cfg.get("controller_kwargs", {}),
    )
    mem = ramulator.memory_system.GenericDRAM(
        clock_ratio=1,
        controllers=[ctrl],
        channel_mapper=ramulator.channel_mapper.CacheLineInterleave(),
    )
    sim = ramulator.Simulation(frontend, mem)
    sim.run()

    c = sim.stats["memory_system"]["controller"]
    if isinstance(c, list):
        c = c[0]
    sim_time_ns = c["cycles"] * spec.time_unit_ns
    row_total = c["row_hits"] + c["row_misses"] + c["row_conflicts"]
    total_GBps = c["total_throughput_MBps"] / 1000
    return {
        "standard": name,
        "trace": trace,
        "bytes_per_request": spec.bytes_per_req,
        "cycles": c["cycles"],
        "sim_time_us": round(sim_time_ns / 1000, 1),
        "refresh_intervals": round(sim_time_ns / (spec.nREFI * spec.tCK_ns), 1),
        "read_reqs": c["num_read_reqs"],
        "write_reqs": c["num_write_reqs"],
        "avg_read_latency_ns": round(c["avg_read_latency"] * spec.time_unit_ns, 2),
        "read_GBps": round(c["read_throughput_MBps"] / 1000, 3),
        "write_GBps": round(c["write_throughput_MBps"] / 1000, 3),
        "total_GBps": round(total_GBps, 3),
        "theoretical_peak_GBps": round(spec.max_theoretical_throughput, 2),
        "percent_of_peak": round(100 * total_GBps / spec.max_theoretical_throughput, 1),
        "row_hits": c["row_hits"],
        "row_misses": c["row_misses"],
        "row_conflicts": c["row_conflicts"],
        "row_hit_rate": round(c["row_hits"] / row_total, 4) if row_total else 0,
        "avg_read_queue_len": round(c["read_queue_len_avg"], 2),
        "avg_write_queue_len": round(c["write_queue_len_avg"], 2),
    }


def save(rows, names):
    """Write results, keeping rows for standards that were not rerun this time."""
    old = []
    if os.path.exists(OUT_FILE):
        with open(OUT_FILE, newline="") as f:
            old = [r for r in csv.DictReader(f) if r["standard"] not in names]
    all_rows = old + rows
    all_rows.sort(key=lambda r: (r["standard"], TRACES.index(r["trace"])))
    with open(OUT_FILE, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(all_rows)


def main():
    names = sys.argv[1:] or sorted(STANDARDS)
    unknown = [n for n in names if n not in STANDARDS]
    if unknown:
        sys.exit(f"Unknown standard(s): {unknown}. Choose from: {sorted(STANDARDS)}")
    missing = [t for t in TRACES if not os.path.exists(os.path.join(TRACE_DIR, f"{t}.trace"))]
    if missing:
        sys.exit(f"Missing traces {missing}. Run `python3 make_traces.py` first.")

    os.makedirs("results", exist_ok=True)
    jobs = [(n, t) for n in names for t in TRACES]
    rows = []
    with ProcessPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {pool.submit(run_one, n, t): (n, t) for n, t in jobs}
        for done, fut in enumerate(as_completed(futures), start=1):
            rows.append(fut.result())
            n, t = futures[fut]
            print(f"[{done}/{len(jobs)}] finished {n} {t}", flush=True)
            save(rows, names)  # save as we go, so stopping early keeps finished runs
    print(f"Done. Results: {OUT_FILE}")


if __name__ == "__main__":
    main()
