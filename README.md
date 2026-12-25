# Exhaustive Verification of Vertex Colouring Game Monotonicity for Graphs on up to 9 Vertices

This work reports an exhaustive computational verification of vertex colouring game monotonicity for all 288,266 non-isomorphic simple graphs with 1–9 vertices, including disconnected graphs.
The game is the standard unordered, Maker-first vertex colouring game without passes.
No counterexample was found in the exhaustive range; this does not establish the conjecture for graphs of arbitrary order.
The additional searches on 10–12 vertices were heuristic, time-limited and non-exhaustive, and their samples may contain isomorphic duplicates.
No claim of priority or of the current unresolved status of the general conjecture is made.

## Scope & Summary

- **Primary result (`results/results_n9.json`)**:
  - Exhaustive check over all simple graphs (connected and disconnected) on $n \le 9$ vertices (total **288,266** non-isomorphic graphs; $n=9$ count **274,668** matches OEIS A000088).
  - Exact necessary-condition filter: $\max(2, \chi(G)) \le k \le \min(\mathrm{col}_g(G) - 2, \Delta(G) - 1)$ (proved free of false negatives for counterexamples $W(G,k) \land \neg W(G,k+1)$).
  - For $n=9$: **140,941** candidate $(G, k)$ pairs passed the filter and were checked with exact minimax search (**164,084** calls). **Counterexamples found: 0.**
- **Supplementary heuristic search (`results/results_structured.json`)**:
  - Non-exhaustive, time-limited (30 min, 8 cores, seed `20261201`) randomized hill-climbing / edge-flip search on $n=10\text{--}12$.
  - Explored **56,807** graphs; **43,395** graphs passed $\mathrm{col}_g(G) - \chi(G) \ge 2$ after **adjacency-list signature deduplication** (not full graph-isomorphism deduplication, so isomorphic duplicates may remain).
  - Exact minimax checked **45,143** $(G, k)$ pairs (54,233 calls). **Counterexamples found: 0.**
  - Note: The asymmetric 9-vertex seed used in `code/search_structured.py` is **not** Hollom's ordered-game counterexample $H_1$; it is a standalone asymmetric seed inspired by sparse-core constructions (corrected following independent audit).

## Independent Verification & Provenance

- Original calculation artifacts and SHA-256 digests are preserved in `results/manifest_s1.json`.
- Independent read-only audit (Codex GPT-6.3 Astra / medium, 2026-12-25) confirmed:
  - Game rules match the standard unordered Maker-first game without passes (as restated in Hollom, arXiv:2308.03528).
  - Necessary-condition filter has no false negatives (mathematically proved).
  - Total graph counts up to $n=9$ match independent Burnside's lemma computation.
  - Independent re-runs for $n=1\text{--}7$ found 0 counterexamples.
  - Audit flagged the misattribution of `hollom_h1_base()` and the deduplication wording in the supplementary $n=10\text{--}12$ run; both are corrected in this release package.

## Contents

- `code/search_n9.py` — Portable parallel generator and exact minimax verifier for $n \le 9$.
- `code/search_structured.py` — Portable supplementary heuristic search for $n=10\text{--}12$ (seed label corrected).
- `code/verify_counterexample.py` — Standalone naive verifier for independent cross-checking.
- `code/test_crosscheck.py` — Automated small-scale cross-check test ($n=2\text{--}5$, $k=1\text{--}4$).
- `results/results_n9.json` — Original exhaustive $n=9$ summary.
- `results/results_structured.json` — Original supplementary $n=10\text{--}12$ summary.
- `results/manifest_s1.json` — Original provenance manifest with SHA-256 digests.
- `LITERATURE_NOTE.md` — Literature check notes (Zhu 1999; Hollom 2024 / arXiv:2308.03528).
- `MANIFEST.sha256` — SHA-256 checksums for all files in this release package.

## Quick Verification

```bash
python3 -B code/test_crosscheck.py
```

## Author

Kenji Sato（phase-shift-research (independent)） · X: [@ks_iq404](https://x.com/ks_iq404)

## License

MIT License (see `LICENSE`).
