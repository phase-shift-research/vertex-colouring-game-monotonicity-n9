#!/usr/bin/env python3
"""
Independent, minimal, human-auditable verifier for the Maker-Breaker vertex colouring game
(Zhu 1999 / Hollom 2024, arXiv:2308.03528v2 Section 1):
- Maker (Alice) moves first, players alternate, no passing.
- Palette is {1, ..., k}; proper colouring maintained at all times.
- Maker wins iff all vertices are coloured; Breaker wins iff any uncoloured vertex has no legal colour.
No heuristic pruning or bit-packing; only memoization on raw state tuple.
"""
from __future__ import annotations

import json
import sys
from functools import lru_cache


def maker_wins_simple(n: int, adj: list[int], k: int) -> bool:
    neighbors = [[u for u in range(n) if (adj[v] >> u) & 1] for v in range(n)]

    @lru_cache(maxsize=None)
    def solve(state: tuple[int, ...]) -> bool:
        coloured = sum(1 for c in state if c != 0)
        if coloured == n:
            return True

        # Check if any uncoloured vertex is already blocked (Breaker wins immediately)
        moves: list[tuple[int, list[int]]] = []
        for v in range(n):
            if state[v] == 0:
                used = {state[u] for u in neighbors[v] if state[u] != 0}
                avail = [c for c in range(1, k + 1) if c not in used]
                if not avail:
                    return False
                moves.append((v, avail))

        maker_turn = (coloured % 2 == 0)
        if maker_turn:
            for v, avail in moves:
                for c in avail:
                    nxt = state[:v] + (c,) + state[v + 1:]
                    if solve(nxt):
                        return True
            return False
        else:
            for v, avail in moves:
                for c in avail:
                    nxt = state[:v] + (c,) + state[v + 1:]
                    if not solve(nxt):
                        return False
            return True

    return solve((0,) * n)


def verify_counterexample(n: int, adj: list[int], k: int) -> dict:
    # Validate simple undirected graph
    assert len(adj) == n
    for v in range(n):
        assert not ((adj[v] >> v) & 1), "self-loop"
        for u in range(n):
            assert ((adj[v] >> u) & 1) == ((adj[u] >> v) & 1), "asymmetric adj"
    w_k = maker_wins_simple(n, adj, k)
    w_k1 = maker_wins_simple(n, adj, k + 1)
    return {
        "n": n,
        "k": k,
        "maker_wins_k": w_k,
        "maker_wins_k_plus_1": w_k1,
        "is_counterexample": bool(w_k and not w_k1),
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python verify_counterexample.py <candidate.json>")
        sys.exit(2)
    payload = json.loads(open(sys.argv[1], encoding="utf-8").read())
    res = verify_counterexample(payload["n"], payload["adj"], payload["k"])
    print(json.dumps(res, indent=2))
    sys.exit(0 if res["is_counterexample"] else 1)
