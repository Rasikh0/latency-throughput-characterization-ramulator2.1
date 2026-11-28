"""Make the report figures from the CSV files in results/.

Run from the ramulator2 folder (after save_curves.py and run_traces.py):
    python3 make_plots.py

Creates (in the figures/ folder):
    fig1_latency_throughput.png    latency vs throughput, one panel per DRAM family
    fig2_normalized_curves.png     same curves, scaled so all standards can be compared
    fig3_traces.png                READ-1 / READ-N / Copy bandwidth and row hit rate
    fig4_read_write_mix.png        how adding writes to the background changes the curve
    fig5_latency_vs_bandwidth.png  unloaded latency vs max bandwidth (question h)
and results/knees.csv (the knee of each curve, used in the report table).
"""

import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

RESULTS = "results"
FIGURES = "figures"

FAMILIES = {
    "DDR": ["DDR3", "DDR4", "DDR5"],
    "LPDDR": ["LPDDR5", "LPDDR6"],
    "GDDR": ["GDDR6", "GDDR7"],
    "HBM": ["HBM1", "HBM2", "HBM3", "HBM4"],
}
FAMILY_COLORMAP = {"DDR": "Blues", "LPDDR": "Greens", "GDDR": "Oranges", "HBM": "Purples"}
STANDARDS = [s for group in FAMILIES.values() for s in group]


def standard_colors():
    """One color per standard; standards in the same family share a color family."""
    colors = {}
    for family, members in FAMILIES.items():
        cmap = plt.get_cmap(FAMILY_COLORMAP[family])
        for i, name in enumerate(members):
            colors[name] = cmap(0.45 + 0.5 * i / max(1, len(members) - 1))
    return colors


COLORS = standard_colors()


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def curve(name, read_ratio=100):
    """(throughput GB/s, latency ns) points for one standard, lightest load first."""
    rows = [r for r in read_csv(os.path.join(RESULTS, f"{name}.csv"))
            if int(r["read_ratio"]) == read_ratio]
    rows.sort(key=lambda r: -int(r["nop_counter"]))
    return ([float(r["throughput_GBps"]) for r in rows],
            [float(r["probe_latency_ns"]) for r in rows])


def find_knee(x, y):
    """Knee = the point farthest below the straight line joining the curve's two ends.

    Both axes are first scaled to 0..1, so the result does not depend on units.
    This is the 'Kneedle' method; it picks the last point before latency shoots up.
    """
    x0, x1, y0, y1 = min(x), max(x), min(y), max(y)
    scores = [(xi - x0) / (x1 - x0) - (yi - y0) / (y1 - y0) for xi, yi in zip(x, y)]
    i = scores.index(max(scores))
    return x[i], y[i]


def fig1_and_knees(summary):
    """Latency-throughput curves by family, with the knee marked."""
    fig, axes = plt.subplots(2, 2, figsize=(11, 8))
    knees = []
    for ax, (family, members) in zip(axes.flat, FAMILIES.items()):
        for name in members:
            x, y = curve(name)
            kx, ky = find_knee(x, y)
            ax.plot(x, y, "-o", ms=3, color=COLORS[name], label=name)
            ax.plot(kx, ky, "k^", ms=8, zorder=5)
            peak = float(summary[name]["theoretical_peak_GBps"])
            unloaded = float(summary[name]["measured_unloaded_latency_ns"])
            knees.append({
                "standard": name,
                "knee_GBps": kx,
                "knee_latency_ns": ky,
                "knee_percent_of_peak": round(100 * kx / peak, 1),
                "knee_latency_over_unloaded": round(ky / unloaded, 2),
                "saturated_latency_ns": max(y),
                "saturated_latency_over_unloaded": round(max(y) / unloaded, 2),
            })
        ax.set_title(f"{family} family")
        ax.set_xlabel("Background throughput (GB/s)")
        ax.set_ylabel("Pointer-chase latency (ns)")
        ax.grid(alpha=0.3)
        ax.legend()
    fig.suptitle("Latency vs. throughput (100% read background, refresh on)   ▲ = knee")
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES, "fig1_latency_throughput.png"), dpi=200)
    plt.close(fig)

    with open(os.path.join(RESULTS, "knees.csv"), "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(knees[0]))
        writer.writeheader()
        writer.writerows(knees)


def fig2(summary):
    """All curves on one plot, scaled to % of peak and multiples of unloaded latency."""
    fig, ax = plt.subplots(figsize=(9, 6))
    for name in STANDARDS:
        x, y = curve(name)
        peak = float(summary[name]["theoretical_peak_GBps"])
        unloaded = float(summary[name]["measured_unloaded_latency_ns"])
        ax.plot([100 * v / peak for v in x], [v / unloaded for v in y],
                "-o", ms=3, color=COLORS[name], label=name)
    ax.set_xlabel("Background throughput (% of theoretical peak)")
    ax.set_ylabel("Latency ÷ unloaded latency")
    ax.set_title("Normalized latency-throughput curves (all standards)")
    ax.grid(alpha=0.3)
    ax.legend(ncol=2)
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES, "fig2_normalized_curves.png"), dpi=200)
    plt.close(fig)


def fig3(summary):
    """Is the highest-bandwidth standard also the lowest-latency one?"""
    fig, ax = plt.subplots(figsize=(8, 5.5))
    for name in STANDARDS:
        bw = float(summary[name]["measured_max_GBps"])
        lat = float(summary[name]["measured_unloaded_latency_ns"])
        ax.scatter(bw, lat, s=70, color=COLORS[name], edgecolor="k", zorder=3)
        offset = {"DDR5": (-38, -14), "HBM2": (6, -13)}.get(name, (6, 4))  # avoid overlaps
        ax.annotate(name, (bw, lat), textcoords="offset points", xytext=offset, fontsize=9)
    ax.set_xlabel("Maximum sustained throughput (GB/s, one channel)")
    ax.set_ylabel("Unloaded pointer-chase latency (ns)")
    ax.set_title("Bandwidth and latency are not the same thing")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES, "fig5_latency_vs_bandwidth.png"), dpi=200)
    plt.close(fig)


def fig4():
    """Diagnostic traces: bandwidth (% of peak) and row-buffer hit rate."""
    rows = {(r["standard"], r["trace"]): r for r in read_csv(os.path.join(RESULTS, "traces.csv"))}
    traces = [("read1", "READ-1"), ("readN_4", "READ-N, N=4"),
              ("readN_16", "READ-N, N=16"), ("copy", "Copy")]
    bar_colors = ["#4C72B0", "#55A868", "#C44E52", "#8172B2"]
    width = 0.8 / len(traces)
    positions = range(len(STANDARDS))

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8), sharex=True)
    for k, ((trace, label), color) in enumerate(zip(traces, bar_colors)):
        xs = [p - 0.4 + width * (k + 0.5) for p in positions]
        ax1.bar(xs, [float(rows[(s, trace)]["percent_of_peak"]) for s in STANDARDS],
                width, color=color, label=label)
        ax2.bar(xs, [100 * float(rows[(s, trace)]["row_hit_rate"]) for s in STANDARDS],
                width, color=color, label=label)
    ax1.set_ylabel("Throughput (% of theoretical peak)")
    ax1.set_title("Diagnostic traces (1,000,000 requests each; READ-N with N=1 is identical to READ-1)")
    ax1.set_ylim(0, 120)
    ax1.set_yticks(range(0, 101, 20))
    ax1.legend(ncol=4, loc="upper center")
    ax2.set_ylabel("Row-buffer hit rate (%)")
    ax2.set_ylim(0, 105)
    ax2.set_xticks(list(positions))
    ax2.set_xticklabels(STANDARDS)
    for ax in (ax1, ax2):
        ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES, "fig3_traces.png"), dpi=200)
    plt.close(fig)


def fig5(names=("DDR4", "HBM3")):
    """Latency-throughput curves as the background traffic gets more writes."""
    ratios = [100, 90, 80, 70, 60, 50]
    cmap = plt.get_cmap("viridis")
    fig, axes = plt.subplots(1, len(names), figsize=(11, 4.5))
    for ax, name in zip(axes, names):
        for i, rr in enumerate(ratios):
            x, y = curve(name, rr)
            ax.plot(x, y, "-o", ms=3, color=cmap(i / (len(ratios) - 1)), label=f"{rr}% reads")
        ax.set_title(name)
        ax.set_xlabel("Background throughput (GB/s, reads + writes)")
        ax.set_ylabel("Pointer-chase latency (ns)")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    fig.suptitle("Effect of writes in the background traffic")
    fig.tight_layout()
    fig.savefig(os.path.join(FIGURES, "fig4_read_write_mix.png"), dpi=200)
    plt.close(fig)


def main():
    os.makedirs(FIGURES, exist_ok=True)
    summary = {r["standard"]: r for r in read_csv(os.path.join(RESULTS, "summary.csv"))}
    fig1_and_knees(summary)
    fig2(summary)
    fig3(summary)
    fig4()
    fig5()
    print(f"Done. Figures are in {FIGURES}/ and the knee table is {RESULTS}/knees.csv")


if __name__ == "__main__":
    main()
