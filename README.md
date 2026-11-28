# Part 2: Memory-System Characterization with Ramulator 2.1

## Software

- Ramulator 2.1 (exact version: see `config/ramulator_version.txt`, which holds the git commit hash and Python version)
- Python 3 with matplotlib

## DRAM configurations

The supplied configuration for each of the 11 standards is in `config/testcases/`
(copied from `tests/latency_throughput/testcases/` in Ramulator). Each file sets the
DRAM organization and timing preset, the controller, and the scheduler.

Settings shared by all runs:

- One channel (one memory controller) per standard
- Refresh enabled: all-bank refresh (`AllBank`)
- Open-row policy, FR-FCFS scheduler (as set in each testcase file)

## How to reproduce (run from the ramulator2 folder, in this order)

| Step | Command | What it does | Output |
|---|---|---|---|
| 1 | `PYTHONPATH=python python3 -m pytest tests/latency_throughput/test_full.py -v -s` | Ramulator's built-in refresh-enabled latency-throughput validation | `full_results.txt` (printout), `tests/latency_throughput/plots/full/` |
| 2 | `PYTHONPATH=python python3 save_curves.py` | Same sweep, saving every point to CSV | `results/<STANDARD>.csv`, `results/summary.csv` |
| 3 | `python3 make_traces.py` | Generates READ-1, READ-N (N = 1, 4, 16) and Copy traces, 1,000,000 requests each | `traces/` |
| 4 | `PYTHONPATH=python python3 run_traces.py` | Runs every trace on all 11 standards | `results/traces.csv` |
| 5 | `python3 make_plots.py` | Makes the report figures (Figures 1–5) and the knee table | `figures/`, `results/knees.csv` |
| 6 | `PYTHONPATH=python python3 check_bankgroups.py` | Controlled experiment for question (i): READ-1 on HBM4 and DDR4 with and without the bank-group penalty (tCCD_L set to tCCD_S) | printed table (Table 4 in the report) |

Latency-throughput sweep settings (`save_curves.py`, same as `test_full.py`):
10,000 latency probes per point, 10,000 warm-up cycles, random-probe latency mode,
background read percentages 100, 90, 80, 70, 60 and 50, and the load levels
(`nop_counters`) listed in each testcase file.

Trace runs (`run_traces.py`): LoadStoreTrace frontend, `RoBaRaCoCh` address mapper
(needed because traces use flat addresses), otherwise the same preset, controller and
scheduler as the testcase file.

## Traces

Format: one request per line, `LD 0x<address>` or `ST 0x<address>`, 64-byte (cache-line) stride.

| Trace | Requests | Loads | Stores |
|---|---|---|---|
| READ-1 (`read1.trace`) | 1,000,000 | 1,000,000 | 0 |
| READ-N, N=1 (`readN_1.trace`, identical to READ-1) | 1,000,000 | 1,000,000 | 0 |
| READ-N, N=4 (`readN_4.trace`) | 1,000,000 | 1,000,000 | 0 |
| READ-N, N=16 (`readN_16.trace`) | 1,000,000 | 1,000,000 | 0 |
| Copy (`copy.trace`) | 1,000,000 | 500,000 | 500,000 |

## Repeatability check (Section 2.5)

```
cp results/traces.csv results/traces_run1.csv
PYTHONPATH=python python3 run_traces.py DDR4
diff <(grep "^DDR4," results/traces_run1.csv) <(grep "^DDR4," results/traces.csv) && echo "IDENTICAL"
```

Result: `IDENTICAL`.

## Knee definition

The knee is the point on each 100%-read curve farthest below the straight line joining
the curve's two ends, after scaling both axes to 0–1 (the "Kneedle" method). Values are
in `results/knees.csv`.
