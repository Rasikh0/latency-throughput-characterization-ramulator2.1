"""Generate the three diagnostic memory traces for Ramulator's LoadStoreTrace frontend.

Run from the ramulator2 folder:
    python3 make_traces.py

Creates (in the traces/ folder), each with exactly 1,000,000 requests:
    read1.trace      READ-1: one sequential read stream     A[0], A[1], A[2], ...
    readN_1.trace    READ-N with N=1 (same as READ-1)
    readN_4.trace    READ-N with N=4:  A[0], B[0], C[0], D[0], A[1], B[1], ...
    readN_16.trace   READ-N with N=16
    copy.trace       Copy A[i] = B[i]:  LD B[0], ST A[0], LD B[1], ST A[1], ...

Trace format (one request per line):  LD 0x<address>   or   ST 0x<address>
"""

import os

TOTAL_REQUESTS = 1_000_000
LINE_BYTES = 64          # one cache line per request
OUT_DIR = "traces"


def write_trace(path, requests):
    """requests is a list of (op, address) pairs, op is 'LD' or 'ST'."""
    with open(path, "w") as f:
        for op, addr in requests:
            f.write(f"{op} 0x{addr:x}\n")


def read_n(n):
    """N sequential read streams, interleaved round-robin.

    The total is fixed at 1,000,000, so each stream gets 1,000,000 / N requests.
    Stream s owns its own block of memory starting right after stream s-1's block.
    """
    per_stream = TOTAL_REQUESTS // n
    stream_bytes = per_stream * LINE_BYTES
    requests = []
    for i in range(per_stream):          # element index within each stream
        for s in range(n):               # visit every stream once per round
            requests.append(("LD", s * stream_bytes + i * LINE_BYTES))
    return requests


def copy():
    """Copy A[i] = B[i]: alternate one load from B and one store to A."""
    pairs = TOTAL_REQUESTS // 2
    b_base = 0
    a_base = pairs * LINE_BYTES          # array A sits right after array B
    requests = []
    for i in range(pairs):
        requests.append(("LD", b_base + i * LINE_BYTES))
        requests.append(("ST", a_base + i * LINE_BYTES))
    return requests


def check(name, requests):
    """Sanity checks, then print the counts for the report."""
    loads = sum(1 for op, _ in requests if op == "LD")
    stores = len(requests) - loads
    footprint_mb = (max(a for _, a in requests) + LINE_BYTES) / 2**20
    assert len(requests) == TOTAL_REQUESTS, f"{name}: wrong length {len(requests)}"
    assert len({a for _, a in requests}) == TOTAL_REQUESTS, f"{name}: repeated address"
    print(f"{name:16s} requests={len(requests):,}  loads={loads:,}  "
          f"stores={stores:,}  memory used={footprint_mb:.0f} MB")


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    traces = {
        "read1.trace": read_n(1),
        "readN_1.trace": read_n(1),
        "readN_4.trace": read_n(4),
        "readN_16.trace": read_n(16),
        "copy.trace": copy(),
    }
    for name, requests in traces.items():
        check(name, requests)
        write_trace(os.path.join(OUT_DIR, name), requests)
    print(f"Done. Traces are in the {OUT_DIR}/ folder.")


if __name__ == "__main__":
    main()
