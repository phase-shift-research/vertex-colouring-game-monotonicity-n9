#!/usr/bin/env python3
"""Automated small-scale cross-check between search_n9.py and verify_counterexample.py."""
from __future__ import annotations

import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import search_n9 as s9
import verify_counterexample as vc


def main() -> int:
    expected_counts = {2: 2, 3: 4, 4: 11, 5: 34}
    prev = [[0]]
    checked = 0
    for n in range(2, 6):
        cur = s9.generate_next_n(prev, n, 1)
        assert len(cur) == expected_counts[n], f"n={n}: got {len(cur)}, expected {expected_counts[n]}"
        for adj in cur:
            for k in range(1, 5):
                w_fast = s9.maker_wins_fast(n, adj, k)
                w_ref = vc.maker_wins_simple(n, adj, k)
                assert w_fast == w_ref, f"mismatch n={n}, adj={adj}, k={k}: fast={w_fast}, ref={w_ref}"
                checked += 1
        prev = cur
    print(f"CROSS-CHECK PASS: n=2..5 (counts={expected_counts}), {checked} (graph, k) pairs matched.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
