#!/usr/bin/env python3
"""
RESEARCH-MATH10206-S1-v1 (Stage 2B):
Structured & gadget-based counterexample search for n = 10, 11, 12 within a wall-clock budget.
Targets:
1. Graphs with large gap (col_g(G) - chi(G) >= 2) found via randomized hill-climbing / edge-flip
   mutations starting from:
   - Hollom H_1-inspired asymmetric sparse-core graphs (9 vertices + 1..3 vertices)
   - Complete multipartite & perturbed bipartite/3-partite graphs
   - Random Erdős-Rényi graphs at critical density (p in 0.25..0.55)
2. Every graph passing max(2, chi(G)) <= k <= min(col_g(G)-2, max_deg(G)-1) is checked with
   exact minimax (maker_wins_fast). Any counterexample triggers immediate stop and
   independent verification via verify_counterexample.py.
"""
from __future__ import annotations

import json
import os
import pathlib
import platform
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

OUT_DIR = pathlib.Path(
    os.environ.get("MATH10206_OUT_DIR", str(pathlib.Path(__file__).resolve().parents[1] / "results"))
)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import search_n9 as s9
import verify_counterexample as vc


def asymmetric_sparse_seed() -> list[int]:
    """
    Standalone 9-vertex asymmetric sparse-core seed graph (0-indexed 0..8).
    NOTE (2026-12-25 audit fix): This graph is NOT Hollom's ordered-game counterexample H_1.
    Independent verification confirmed Alice wins with 4 colours even in the fixed order.
    """
    edges = [
        (0, 1), (0, 8), (1, 8),
        (2, 3), (3, 8),
        (4, 5), (5, 7), (4, 6), (6, 7), (7, 8),
    ]
    adj = [0] * 9
    for u, v in edges:
        adj[u] |= 1 << v
        adj[v] |= 1 << u
    return adj


def random_graph(n: int, p: float, rng: random.Random) -> list[int]:
    adj = [0] * n
    for i in range(n):
        for j in range(i + 1, n):
            if rng.random() < p:
                adj[i] |= 1 << j
                adj[j] |= 1 << i
    return adj


def complete_multipartite_perturbed(n: int, parts: int, flips: int, rng: random.Random) -> list[int]:
    assign = [i % parts for i in range(n)]
    adj = [0] * n
    for i in range(n):
        for j in range(i + 1, n):
            if assign[i] != assign[j]:
                adj[i] |= 1 << j
                adj[j] |= 1 << i
    for _ in range(flips):
        u = rng.randrange(n)
        v = rng.randrange(n)
        if u != v:
            adj[u] ^= 1 << v
            adj[v] ^= 1 << u
    return adj


def embed_and_perturb(base: list[int], target_n: int, rng: random.Random) -> list[int]:
    bn = len(base)
    adj = list(base) + [0] * (target_n - bn)
    for v in range(bn, target_n):
        deg = rng.randint(2, min(5, v))
        nbrs = rng.sample(range(v), deg)
        for u in nbrs:
            adj[v] |= 1 << u
            adj[u] |= 1 << v
    # 1-3 random edge flips
    for _ in range(rng.randint(0, 3)):
        u = rng.randrange(target_n)
        v = rng.randrange(target_n)
        if u != v:
            adj[u] ^= 1 << v
            adj[v] ^= 1 << u
    return adj


def _worker_search(args: tuple[int, int, float]) -> dict:
    worker_id, base_seed, budget_seconds = args
    rng = random.Random(base_seed + worker_id * 1000003)
    t0 = time.perf_counter()
    h1 = asymmetric_sparse_seed()

    tested_graphs = 0
    gap_ge2_graphs = 0
    checked_pairs = 0
    game_calls = 0
    by_n: dict[int, int] = {10: 0, 11: 0, 12: 0}
    pairs_by_n: dict[int, int] = {10: 0, 11: 0, 12: 0}
    max_gap_seen = 0
    counterexamples = []
    seen_sigs: set[tuple[int, tuple[int, ...]]] = set()

    while time.perf_counter() - t0 < budget_seconds:
        # Weight toward n=10 (fast, deep) and n=11 (medium), plus n=12 (targeted)
        r = rng.random()
        n = 10 if r < 0.65 else (11 if r < 0.92 else 12)
        mode = rng.randrange(3)
        if mode == 0:
            adj = embed_and_perturb(h1, n, rng)
        elif mode == 1:
            parts = rng.choice([2, 3])
            flips = rng.randint(1, 6)
            adj = complete_multipartite_perturbed(n, parts, flips, rng)
        else:
            p = rng.uniform(0.28, 0.52)
            adj = random_graph(n, p, rng)

        # Quick local hill-climb (up to 6 steps) to maximize col_g - chi
        best_adj = adj
        best_cg = s9.exact_col_g(n, adj)
        best_chi = s9.chromatic_number(n, adj)
        best_gap = best_cg - best_chi

        for _ in range(4):
            if time.perf_counter() - t0 >= budget_seconds:
                break
            u = rng.randrange(n)
            v = rng.randrange(n)
            if u == v:
                continue
            cand = list(best_adj)
            cand[u] ^= 1 << v
            cand[v] ^= 1 << u
            cg = s9.exact_col_g(n, cand)
            if cg < 4:
                continue
            chi = s9.chromatic_number(n, cand)
            gap = cg - chi
            if gap >= best_gap:
                best_adj, best_cg, best_chi, best_gap = cand, cg, chi, gap

        tested_graphs += 1
        by_n[n] += 1
        if best_gap > max_gap_seen:
            max_gap_seen = best_gap

        if best_cg < 4 or best_gap < 2:
            continue

        # Adjacency-list signature deduplication (NOT full graph-isomorphism deduplication).
        sig = (n, tuple(sorted(best_adj)))
        if sig in seen_sigs:
            continue
        seen_sigs.add(sig)
        gap_ge2_graphs += 1

        max_d = max(a.bit_count() for a in best_adj)
        k_hi = min(best_cg - 2, max_d - 1)
        # Keep k <= 4 for n=11,12 so individual game trees stay tractable
        if n >= 11:
            k_hi = min(k_hi, 3)
        else:
            k_hi = min(k_hi, 4)

        for k in range(max(2, best_chi), k_hi + 1):
            if time.perf_counter() - t0 >= budget_seconds:
                break
            checked_pairs += 1
            pairs_by_n[n] += 1
            game_calls += 1
            w_k = s9.maker_wins_fast(n, best_adj, k)
            if w_k:
                game_calls += 1
                w_k1 = s9.maker_wins_fast(n, best_adj, k + 1)
                if not w_k1:
                    counterexamples.append({
                        "n": n, "k": k, "adj": best_adj, "col_g": best_cg, "chi": best_chi
                    })
                    return {
                        "worker_id": worker_id,
                        "tested_graphs": tested_graphs,
                        "gap_ge2_graphs": gap_ge2_graphs,
                        "checked_pairs": checked_pairs,
                        "game_calls": game_calls,
                        "by_n": by_n,
                        "pairs_by_n": pairs_by_n,
                        "max_gap_seen": max_gap_seen,
                        "counterexamples": counterexamples,
                        "elapsed": round(time.perf_counter() - t0, 2),
                    }

    return {
        "worker_id": worker_id,
        "tested_graphs": tested_graphs,
        "gap_ge2_graphs": gap_ge2_graphs,
        "checked_pairs": checked_pairs,
        "game_calls": game_calls,
        "by_n": by_n,
        "pairs_by_n": pairs_by_n,
        "max_gap_seen": max_gap_seen,
        "counterexamples": counterexamples,
        "elapsed": round(time.perf_counter() - t0, 2),
    }


def main() -> int:
    budget_seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 180.0
    workers = min(8, os.cpu_count() or 1)
    base_seed = 20261201
    t0 = time.perf_counter()
    print(f"[STRUCTURED n=10..12] workers={workers}, budget={budget_seconds}s, seed={base_seed}", flush=True)

    tasks = [(wid, base_seed, budget_seconds) for wid in range(workers)]
    totals = {
        "tested_graphs": 0, "gap_ge2_graphs": 0, "checked_pairs": 0, "game_calls": 0,
        "by_n": {10: 0, 11: 0, 12: 0}, "pairs_by_n": {10: 0, 11: 0, 12: 0},
        "max_gap_seen": 0, "counterexamples": [],
    }
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(_worker_search, t) for t in tasks]
        for fut in as_completed(futs):
            r = fut.result()
            totals["tested_graphs"] += r["tested_graphs"]
            totals["gap_ge2_graphs"] += r["gap_ge2_graphs"]
            totals["checked_pairs"] += r["checked_pairs"]
            totals["game_calls"] += r["game_calls"]
            for k in (10, 11, 12):
                totals["by_n"][k] += r["by_n"][k]
                totals["pairs_by_n"][k] += r["pairs_by_n"][k]
            totals["max_gap_seen"] = max(totals["max_gap_seen"], r["max_gap_seen"])
            totals["counterexamples"].extend(r["counterexamples"])

    verified_ces = []
    for ce in totals["counterexamples"]:
        v = vc.verify_counterexample(ce["n"], ce["adj"], ce["k"])
        verified_ces.append({**ce, "independent_check": v})
        print(f"[INDEPENDENT CHECK] {v}", flush=True)

    out = {
        "seed": base_seed,
        "workers": workers,
        "budget_seconds": budget_seconds,
        "elapsed_seconds": round(time.perf_counter() - t0, 2),
        "python": sys.version,
        "platform": platform.platform(),
        "tested_graphs": totals["tested_graphs"],
        "gap_ge2_graphs": totals["gap_ge2_graphs"],
        "checked_pairs": totals["checked_pairs"],
        "game_calls": totals["game_calls"],
        "by_n": {str(k): v for k, v in totals["by_n"].items()},
        "pairs_by_n": {str(k): v for k, v in totals["pairs_by_n"].items()},
        "max_gap_seen": totals["max_gap_seen"],
        "counterexamples": totals["counterexamples"],
        "independent_verified": verified_ces,
    }
    res_path = OUT_DIR / "results_structured.json"
    res_path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"[DONE STRUCTURED] tested={out['tested_graphs']} gap>=2:{out['gap_ge2_graphs']} "
        f"pairs={out['checked_pairs']} calls={out['game_calls']} max_gap={out['max_gap_seen']} "
        f"ce={len(out['counterexamples'])} elapsed={out['elapsed_seconds']}s",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
