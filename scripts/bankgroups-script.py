"""Controlled experiment for question (i): is READ-1 slow because of bank groups?

Runs READ-1 on HBM4 and DDR4 twice: once with normal timings, and once with
tCCD_L (back-to-back reads in the same bank group) set equal to tCCD_S (different
bank groups). If the bank-group spacing is what limits READ-1, removing it should
raise READ-1 bandwidth close to the READ-N results.

Run from the ramulator2 folder, after make_traces.py:
    PYTHONPATH=python python3 check_bankgroups.py
"""

import ramulator

from tests.latency_throughput.testcases import STANDARDS
from tests.latency_throughput.utils.spec import resolve_spec


def run_read1(name, **timing_overrides):
    cfg = STANDARDS[name]
    spec = resolve_spec(cfg)
    dram = getattr(ramulator.dram, cfg["dram_class"])(
        org_preset=cfg["org_preset"], timing_preset=cfg["timing_preset"], **timing_overrides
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
        clock_ratio=1, controllers=[ctrl],
        channel_mapper=ramulator.channel_mapper.CacheLineInterleave(),
    )
    frontend = ramulator.frontend.LoadStoreTrace(
        clock_ratio=cfg["frontend_clock_ratio"], path="traces/read1.trace"
    )
    sim = ramulator.Simulation(frontend, mem)
    sim.run()
    c = sim.stats["memory_system"]["controller"]
    c = c[0] if isinstance(c, list) else c
    gbps = c["total_throughput_MBps"] / 1000
    return gbps, 100 * gbps / spec.max_theoretical_throughput


def main():
    print(f"{'Standard':9s} {'tCCD_L':>16s} {'READ-1 GB/s':>12s} {'% of peak':>10s}")
    for name, ccd_s in [("HBM4", 2), ("DDR4", 4)]:
        for label, overrides in [("normal", {}), (f"= tCCD_S ({ccd_s})", {"nCCDL": ccd_s})]:
            gbps, pct = run_read1(name, **overrides)
            print(f"{name:9s} {label:>16s} {gbps:12.2f} {pct:9.1f}%")


if __name__ == "__main__":
    main()
