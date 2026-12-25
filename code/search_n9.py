#!/usr/bin/env python3
"""
RESEARCH-MATH10206-S1-v1 (Stage 1-2):
8-core parallel exact generator and monotonicity verifier for ALL 274,668 non-isomorphic
simple graphs on n = 9 vertices (OEIS A000088).
Uses:
- Exact lossless minimum-degree augmentation (verified by exact OEIS count 274,668)
- 2-round Weisfeiler-Lehman refinement for fast exact canonicalization
- Proved necessary condition: max(2, chi(G)) <= k <= min(col_g(G) - 2, max_deg(G) - 1)
- Exact bit-packed minimax solver with colour-symmetry canonicalization
- Independent cross-verification via verify_counterexample.py if any counterexample is found.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import os
import pathlib
import platform
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

OUT_DIR = pathlib.Path(
    os.environ.get("MATH10206_OUT_DIR", str(pathlib.Path(__file__).resolve().parents[1] / "results"))
)


def canonical_graph_key(n: int, adj: list[int]) -> bytes:
    """Exact canonical form using 2-round colour refinement + within-class permutations."""
    colors = [a.bit_count() for a in adj]
    for _ in range(2):
        sigs = []
        for v in range(n):
            nb_c = []
            nb = adj[v]
            while nb:
                lsb = nb & -nb
                u = lsb.bit_length() - 1
                nb ^= lsb
                nb_c.append(colors[u])
            nb_c.sort()
            sigs.append((colors[v], tuple(nb_c)))
        uniq = {s: i for i, s in enumerate(sorted(set(sigs)))}
        new_colors = [uniq[s] for s in sigs]
        if new_colors == colors:
            break
        colors = new_colors

    groups: dict[int, list[int]] = {}
    for v, c in enumerate(colors):
        groups.setdefault(c, []).append(v)
    ordered_groups = [groups[c] for c in sorted(groups.keys())]

    best: int | None = None
    for combo in itertools.product(*(itertools.permutations(g) for g in ordered_groups)):
        perm = [v for grp in combo for v in grp]
        code = 0
        bit = 0
        for i in range(n):
            ai = adj[perm[i]]
            for j in range(i + 1, n):
                if (ai >> perm[j]) & 1:
                    code |= 1 << bit
                bit += 1
        if best is None or code < best:
            best = code
    return best.to_bytes((n * (n - 1) // 2 + 7) // 8, "little")


def _gen_chunk(args: tuple[int, list[list[int]]]) -> dict[bytes, list[int]]:
    n, parents = args
    prev_n = n - 1
    local: dict[bytes, list[int]] = {}
    full_masks = range(1 << prev_n)
    for g in parents:
        base_degs = [a.bit_count() for a in g]
        for mask in full_masks:
            d_new = mask.bit_count()
            # Lossless minimum-degree pruning: every n-vertex graph has a min-degree vertex v,
            # so requiring deg(new_v) <= min(deg(u) for u < prev_n) covers all graphs exactly!
            ok = True
            for u in range(prev_n):
                du = base_degs[u] + ((mask >> u) & 1)
                if d_new > du:
                    ok = False
                    break
            if not ok:
                continue
            adj = list(g) + [mask]
            m = mask
            while m:
                lsb = m & -m
                u = lsb.bit_length() - 1
                m ^= lsb
                adj[u] |= 1 << prev_n
            key = canonical_graph_key(n, adj)
            if key not in local:
                local[key] = adj
    return local


def generate_next_n(prev_graphs: list[list[int]], n: int, workers: int) -> list[list[int]]:
    if len(prev_graphs) < 100 or workers <= 1:
        return list(_gen_chunk((n, prev_graphs)).values())
    chunk_size = max(1, (len(prev_graphs) + workers * 4 - 1) // (workers * 4))
    chunks = [(n, prev_graphs[i:i + chunk_size]) for i in range(0, len(prev_graphs), chunk_size)]
    merged: dict[bytes, list[int]] = {}
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for res in ex.map(_gen_chunk, chunks):
            for k, v in res.items():
                if k not in merged:
                    merged[k] = v
    return list(merged.values())


def exact_col_g(n: int, adj: list[int]) -> int:
    full = (1 << n) - 1
    memo: dict[int, int] = {}

    def solve(marked: int) -> int:
        if marked == full:
            return 0
        if marked in memo:
            return memo[marked]
        if (marked.bit_count() & 1) == 0:
            best = n
            rem = full ^ marked
            while rem:
                lsb = rem & -rem
                v = lsb.bit_length() - 1
                rem ^= lsb
                d = (adj[v] & marked).bit_count()
                if d >= best:
                    continue
                sub = solve(marked | lsb)
                val = d if d > sub else sub
                if val < best:
                    best = val
                    if best == 0:
                        break
            memo[marked] = best
            return best
        else:
            best = 0
            rem = full ^ marked
            while rem:
                lsb = rem & -rem
                v = lsb.bit_length() - 1
                rem ^= lsb
                d = (adj[v] & marked).bit_count()
                sub = solve(marked | lsb)
                val = d if d > sub else sub
                if val > best:
                    best = val
            memo[marked] = best
            return best

    return 1 + solve(0)


def is_k_colorable(n: int, adj: list[int], k: int) -> bool:
    if k <= 0:
        return n == 0
    if k == 1:
        return all(a == 0 for a in adj)
    colors = [0] * n

    def bt(v: int, max_used: int) -> bool:
        if v == n:
            return True
        used_mask = 0
        nb = adj[v]
        while nb:
            lsb = nb & -nb
            u = lsb.bit_length() - 1
            nb ^= lsb
            if u < v:
                used_mask |= 1 << colors[u]
        limit = k if k < max_used + 1 else max_used + 1
        for c in range(1, limit + 1):
            if not (used_mask & (1 << c)):
                colors[v] = c
                if bt(v + 1, c if c > max_used else max_used):
                    return True
        colors[v] = 0
        return False

    return bt(0, 0)


def chromatic_number(n: int, adj: list[int]) -> int:
    for k in range(1, n + 1):
        if is_k_colorable(n, adj, k):
            return k
    return n


def maker_wins_fast(n: int, adj: list[int], k: int) -> bool:
    """
    Exact bit-packed minimax solver for k <= 15 (4 bits per vertex).
    """
    if k <= 0:
        return n == 0
    if k == 1:
        return all(a == 0 for a in adj)
    degs = [a.bit_count() for a in adj]
    if all(d < k for d in degs):
        return True
    full_color_mask = (1 << k) - 1
    shifts = [4 * v for v in range(n)]
    memo: dict[int, bool] = {}

    def canon_int(state: int) -> int:
        # Canonicalize colour labels 1..k by first appearance across vertices 0..n-1
        m = [0] * (k + 1)
        nxt = 1
        out = 0
        for v in range(n):
            c = (state >> shifts[v]) & 15
            if c:
                mc = m[c]
                if mc == 0:
                    mc = nxt
                    m[c] = mc
                    nxt += 1
                out |= mc << shifts[v]
        return out

    def solve(state: int, coloured_count: int) -> bool:
        if coloured_count == n:
            return True

        all_safe = True
        max_used = 0
        uncoloured = []
        for v in range(n):
            cv = (state >> shifts[v]) & 15
            if cv:
                if cv > max_used:
                    max_used = cv
            else:
                if degs[v] >= k:
                    all_safe = False
                nb = adj[v]
                used = 0
                while nb:
                    lsb = nb & -nb
                    u = lsb.bit_length() - 1
                    nb ^= lsb
                    cu = (state >> shifts[u]) & 15
                    if cu:
                        used |= 1 << (cu - 1)
                avail = full_color_mask ^ used
                if avail == 0:
                    return False
                uncoloured.append((v, avail))

        if all_safe:
            return True

        key = canon_int(state)
        res = memo.get(key)
        if res is not None:
            return res

        alice_turn = (coloured_count & 1) == 0
        allowed_new_mask = (1 << (k if k < max_used + 1 else max_used + 1)) - 1
        uncoloured.sort(key=lambda item: item[1].bit_count())

        if alice_turn:
            for v, avail in uncoloured:
                cand = avail & allowed_new_mask
                sh = shifts[v]
                while cand:
                    lsb = cand & -cand
                    c = lsb.bit_length()
                    cand ^= lsb
                    if solve(state | (c << sh), coloured_count + 1):
                        memo[key] = True
                        return True
            memo[key] = False
            return False
        else:
            for v, avail in uncoloured:
                cand = avail & allowed_new_mask
                sh = shifts[v]
                while cand:
                    lsb = cand & -cand
                    c = lsb.bit_length()
                    cand ^= lsb
                    if not solve(state | (c << sh), coloured_count + 1):
                        memo[key] = False
                        return False
            memo[key] = True
            return True

    return solve(0, 0)


def _check_chunk(args: tuple[int, int, list[list[int]]]) -> dict:
    n, offset, graphs = args
    col_g_ge4 = 0
    filtered_pairs = 0
    game_calls = 0
    max_col_g = 0
    counterexamples = []
    pair_by_k: dict[int, int] = {}

    for i, adj in enumerate(graphs):
        cg = exact_col_g(n, adj)
        if cg > max_col_g:
            max_col_g = cg
        if cg < 4:
            continue
        col_g_ge4 += 1
        max_d = max(a.bit_count() for a in adj)
        k_hi = min(cg - 2, max_d - 1)
        if k_hi < 2:
            continue
        chi = chromatic_number(n, adj)
        for k in range(max(2, chi), k_hi + 1):
            filtered_pairs += 1
            pair_by_k[k] = pair_by_k.get(k, 0) + 1
            game_calls += 1
            w_k = maker_wins_fast(n, adj, k)
            if w_k:
                game_calls += 1
                w_k1 = maker_wins_fast(n, adj, k + 1)
                if not w_k1:
                    counterexamples.append({
                        "n": n, "idx": offset + i, "k": k, "adj": adj, "col_g": cg, "chi": chi
                    })
    return {
        "count": len(graphs),
        "max_col_g": max_col_g,
        "col_g_ge4": col_g_ge4,
        "filtered_pairs": filtered_pairs,
        "game_calls": game_calls,
        "pair_by_k": pair_by_k,
        "counterexamples": counterexamples,
    }


def main() -> int:
    workers = min(8, os.cpu_count() or 1)
    t_all = time.perf_counter()
    print(f"[INIT] workers={workers}, python={sys.version.split()[0]}", flush=True)

    # 1. Generate n = 1..8 and verify exact OEIS A000088 counts + Stage 0 reproduction
    oeis = {1: 1, 2: 2, 3: 4, 4: 11, 5: 34, 6: 156, 7: 1044, 8: 12346, 9: 274668}
    graphs: list[list[int]] = [[0]]
    for n in range(2, 9):
        t0 = time.perf_counter()
        graphs = generate_next_n(graphs, n, workers if n >= 7 else 1)
        dt = time.perf_counter() - t0
        assert len(graphs) == oeis[n], f"n={n}: got {len(graphs)}, expected {oeis[n]}"
        print(f"[GEN n={n}] count={len(graphs)} (OEIS exact) in {dt:.2f}s", flush=True)

    # Exact reproduction check on n = 8 against Stage 0 (expected: 3495 pairs, 3861 calls, 0 CE)
    t_v8 = time.perf_counter()
    chunks8 = [(8, i, graphs[i:i + 500]) for i in range(0, len(graphs), 500)]
    tot8_pairs = tot8_calls = 0
    tot8_ce = []
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for res in ex.map(_check_chunk, chunks8):
            tot8_pairs += res["filtered_pairs"]
            tot8_calls += res["game_calls"]
            tot8_ce.extend(res["counterexamples"])
    dt8 = time.perf_counter() - t_v8
    assert tot8_pairs == 3495 and tot8_calls == 3861 and len(tot8_ce) == 0, (
        f"Stage 0 mismatch on n=8: pairs={tot8_pairs}, calls={tot8_calls}, ce={len(tot8_ce)}"
    )
    print(f"[REPRO n=8] EXACT MATCH with Stage 0 (pairs=3495, calls=3861, ce=0) in {dt8:.2f}s", flush=True)

    # 2. Generate all 274,668 non-isomorphic simple graphs on n = 9
    t_g9 = time.perf_counter()
    g9 = generate_next_n(graphs, 9, workers)
    dt_g9 = time.perf_counter() - t_g9
    assert len(g9) == oeis[9], f"n=9: got {len(g9)}, expected {oeis[9]}"
    print(f"[GEN n=9] count={len(g9)} (OEIS A000088 EXACT) in {dt_g9:.2f}s", flush=True)

    # 3. Verify all 274,668 graphs on n = 9 across 8 cores
    t_v9 = time.perf_counter()
    chunk_size = 1000
    chunks9 = [(9, i, g9[i:i + chunk_size]) for i in range(0, len(g9), chunk_size)]
    done_graphs = 0
    col_g_ge4 = 0
    filtered_pairs = 0
    game_calls = 0
    max_col_g = 0
    pair_by_k: dict[int, int] = {}
    counterexamples = []
    next_log = 25000

    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(_check_chunk, ch) for ch in chunks9]
        for fut in as_completed(futs):
            res = fut.result()
            done_graphs += res["count"]
            col_g_ge4 += res["col_g_ge4"]
            filtered_pairs += res["filtered_pairs"]
            game_calls += res["game_calls"]
            if res["max_col_g"] > max_col_g:
                max_col_g = res["max_col_g"]
            for kk, vv in res["pair_by_k"].items():
                pair_by_k[kk] = pair_by_k.get(kk, 0) + vv
            counterexamples.extend(res["counterexamples"])
            if done_graphs >= next_log or done_graphs == len(g9):
                el = time.perf_counter() - t_v9
                print(
                    f"[PROGRESS n=9] {done_graphs}/{len(g9)} ({100*done_graphs/len(g9):.1f}%) "
                    f"pairs={filtered_pairs} calls={game_calls} ce={len(counterexamples)} elapsed={el:.1f}s",
                    flush=True,
                )
                next_log += 25000

    dt_v9 = time.perf_counter() - t_v9

    # Independent cross-check if any counterexample was found!
    verified_ces = []
    if counterexamples:
        import verify_counterexample as vc
        for ce in counterexamples:
            v = vc.verify_counterexample(ce["n"], ce["adj"], ce["k"])
            verified_ces.append({**ce, "independent_check": v})
            print(f"[INDEPENDENT CHECK] {v}", flush=True)

    out = {
        "n": 9,
        "workers": workers,
        "python": sys.version,
        "platform": platform.platform(),
        "repro_n8": {"pairs": tot8_pairs, "calls": tot8_calls, "ce": len(tot8_ce), "seconds": round(dt8, 4)},
        "gen_n9_seconds": round(dt_g9, 4),
        "verify_n9_seconds": round(dt_v9, 4),
        "total_graphs": len(g9),
        "max_col_g": max_col_g,
        "col_g_ge4": col_g_ge4,
        "filtered_pairs": filtered_pairs,
        "pair_by_k": {str(k): v for k, v in sorted(pair_by_k.items())},
        "game_calls": game_calls,
        "counterexamples": counterexamples,
        "independent_verified": verified_ces,
        "total_elapsed_seconds": round(time.perf_counter() - t_all, 4),
    }
    res_path = OUT_DIR / "results_n9.json"
    res_path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[DONE n=9] Saved {res_path} (total {out['total_elapsed_seconds']}s, ce={len(counterexamples)})", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
