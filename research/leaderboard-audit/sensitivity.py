"""Sensitivity and descriptive numbers for the ties paper (revision of 2026-12-22).

Does NOT change the paper's primary definitions. It recomputes, from the raw eval-arena files and
with the same filters and the same osel.stats functions as audit.py / tied_groups.py:

  * models in file vs. models kept by the binary filter, and files that yield no benchmark;
  * the headline (#1 not separated from some other model) on all 27 benchmarks, excluding the
    2-model benchmarks, and excluding benchmarks with < 5 kept models;
  * task-set overlap between benchmark files (Jaccard of example ids) -> de-duplicated families;
  * Holm (within benchmark, over the comparisons with #1) and mid-p McNemar sensitivity counts;
  * discordance rates (#1-#2 pairs and all adjacent pairs);
  * agreement between the exact McNemar test and the Newcombe interval;
  * Newcombe (1998) Table III reference values for method 10;
  * SHA-256 of the data tarball.

Usage: python sensitivity.py RAW_DIR (containing data/ and data.tar.gz) > sensitivity-output.txt
"""

from __future__ import annotations

import hashlib
import json
import math
import statistics as st
import sys
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

from osel import stats

ALPHA = 0.05


def load(path: Path) -> dict[str, dict[str, float]]:
    table: dict[str, dict[str, float]] = defaultdict(dict)
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                table[r["model"]][str(r["example_id"])] = float(r["pass1"])
    return table


def mid_p(b: int, c: int) -> float:
    """Two-sided mid-p McNemar (Fagerland et al. 2013): 2 * [P(X < k) + P(X = k) / 2], X ~ Bin(b+c, 1/2)."""
    m = b + c
    if m == 0:
        return 1.0
    k = min(b, c)
    below = sum(math.comb(m, i) for i in range(k))
    return min(1.0, float(Fraction(2 * below + math.comb(m, k), 2**m)))


def holm(ps: list[float]) -> list[float]:
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    adj = [0.0] * len(ps)
    running = 0.0
    m = len(ps)
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * ps[i]))
        adj[i] = running
    return adj


def main(raw: str) -> None:
    raw_dir = Path(raw)
    tar = raw_dir / "data.tar.gz"
    print("SHA-256 data.tar.gz:", hashlib.sha256(tar.read_bytes()).hexdigest())

    # Newcombe Table III, method 10 (cells a=both, b, c, d=neither as in the paper's examples).
    print("\nNewcombe (1998) Table III, method 10 reference check:")
    for cells, ref in [((36, 12, 2, 0), (0.0569, 0.3404)), ((20, 12, 2, 16), (0.0562, 0.3292)),
                       ((18, 12, 2, 18), (0.0562, 0.3290)), ((36, 14, 0, 0), (0.1528, 0.4167))]:
        a, b, c, d = cells
        # difference p1 - p2 with p1 = (a+b)/n: osel returns current - baseline = (c - b)/n,
        # so pass b and c swapped to get the published orientation.
        iv = stats.newcombe_paired_interval(a, c, b, d)
        print(f"  {cells}: osel ({iv.low:.4f}, {iv.high:.4f}) published {ref}",
              "OK" if (round(iv.low, 4), round(iv.high, 4)) == ref else "MISMATCH")

    files = sorted((raw_dir / "data").glob("*.jsonl"))
    per = {}
    print("\nFiles: benchmark, models_in_file, models_kept, questions")
    ids_by = {}
    for p in files:
        t = load(p)
        kept = {m: s for m, s in t.items() if s and stats.is_binary(list(s.values()))}
        allids = set().union(*(set(s) for s in t.values())) if t else set()
        ids_by[p.stem] = allids
        if len(kept) < 2:
            print(f"  {p.stem}: {len(t)} in file, {len(kept)} kept -> DROPPED (no benchmark)")
            continue
        common = sorted(set.intersection(*(set(s) for s in kept.values())))
        allq = set().union(*(set(s) for s in kept.values()))
        acc = {m: sum(s[i] for i in common) / len(common) for m, s in kept.items()}
        ranked = sorted(acc, key=lambda m: (-acc[m], m))
        print(f"  {p.stem}: {len(t)} in file, {len(kept)} kept, {len(common)} common q "
              f"(of {len(allq)} answered by any kept model)")
        top = ranked[0]
        vs_top = []
        for m in ranked[1:]:
            ex = stats.paired_binary([kept[m][i] for i in common], [kept[top][i] for i in common])
            vs_top.append((m, ex))
        adj = []
        for hi, lo in zip(ranked, ranked[1:]):  # noqa: B905
            ex = stats.paired_binary([kept[lo][i] for i in common], [kept[hi][i] for i in common])
            adj.append(ex)
        per[p.stem] = dict(in_file=len(t), kept=len(kept), n=len(common), vs_top=vs_top, adj=adj)

    def resolved(ex, p=None):
        p = ex.mcnemar_p if p is None else p
        return p < ALPHA and ex.interval.excludes_zero()

    def headline(names):
        tied_b = [b for b in names if any(not resolved(ex) for _, ex in per[b]["vs_top"])]
        n_models = sum(sum(not resolved(ex) for _, ex in per[b]["vs_top"]) for b in names)
        return tied_b, n_models

    allb = sorted(per)
    print(f"\nBenchmarks with a result: {len(allb)}")
    for label, names in [("all", allb), ("excluding 2-model", [b for b in allb if per[b]["kept"] > 2]),
                         ("excluding <5 kept models", [b for b in allb if per[b]["kept"] >= 5])]:
        tb, nm = headline(names)
        adj_tot = sum(len(per[b]["adj"]) for b in names)
        adj_un = sum(sum(not resolved(ex) for ex in per[b]["adj"]) for b in names)
        print(f"  {label}: #1 not separated on {len(tb)} of {len(names)}; models not separated "
              f"from #1: {nm}; adjacent unresolved {adj_un}/{adj_tot} ({100*adj_un/adj_tot:.1f}%)")
    tb_all, _ = headline(allb)
    print("  tied benchmarks:", ", ".join(tb_all))

    # Task-set overlap
    print("\nTask-set overlap (Jaccard of example ids >= 0.05, or containment >= 0.9):")
    names = allb
    parent = {b: b for b in names}

    def find(x):
        while parent[x] != x:
            x = parent[x]
        return x
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            A, B = ids_by[a], ids_by[b]
            inter = len(A & B)
            if not inter:
                continue
            jac = inter / len(A | B)
            cont = inter / min(len(A), len(B))
            if jac >= 0.05 or cont >= 0.9:
                print(f"  {a} ~ {b}: |A|={len(A)} |B|={len(B)} shared={inter} jaccard={jac:.2f} containment={cont:.2f}")  # noqa: E501
                parent[find(a)] = find(b)
    fams = defaultdict(list)
    for b in names:
        fams[find(b)].append(b)
    print(f"  distinct task families among {len(names)}: {len(fams)}")
    tied_fams = {find(b) for b in tb_all}
    print(f"  distinct task families among the {len(tb_all)} tied benchmarks: {len(tied_fams)}")
    for f, members in fams.items():  # noqa: B007
        print("   family:", members)

    # Holm and mid-p
    holm_models = 0
    holm_b = 0
    mid_models = 0
    mid_b = 0
    for b in allb:
        vt = per[b]["vs_top"]
        adjp = holm([ex.mcnemar_p for _, ex in vt])
        h = sum(not resolved(ex, p) for (_, ex), p in zip(vt, adjp))  # noqa: B905
        holm_models += h
        holm_b += h > 0
        mp = [mid_p(ex.discordant_b, ex.discordant_c) for _, ex in vt]
        mtied = sum(not (p < ALPHA and ex.interval.excludes_zero()) for (_, ex), p in zip(vt, mp))  # noqa: B905
        mid_models += mtied
        mid_b += mtied > 0
    print(f"\nHolm within benchmark (vs #1): {holm_models} models not separated, on {holm_b} benchmarks")
    print(f"mid-p McNemar (vs #1, same interval rule): {mid_models} models not separated, on {mid_b} benchmarks")  # noqa: E501
    adj_mid = sum(sum(not (mid_p(ex.discordant_b, ex.discordant_c) < ALPHA and ex.interval.excludes_zero())
                      for ex in per[b]["adj"]) for b in allb)
    print(f"mid-p adjacent unresolved: {adj_mid}/{sum(len(per[b]['adj']) for b in allb)}")

    # Discordance rates
    top2 = [(per[b]["adj"][0].discordant_b + per[b]["adj"][0].discordant_c) / per[b]["n"] for b in allb]
    alladj = [(ex.discordant_b + ex.discordant_c) / per[b]["n"] for b in allb for ex in per[b]["adj"]]
    q = st.quantiles(alladj, n=4)
    print(f"\nDiscordance rate #1-#2 (27 pairs): median {100*st.median(top2):.1f}%")
    print(f"Discordance rate all adjacent: median {100*st.median(alladj):.1f}% IQR {100*q[0]:.1f}-{100*q[2]:.1f}%")  # noqa: E501

    # Test vs interval agreement
    def disagree(exs):
        p_only = sum(ex.mcnemar_p < ALPHA and not ex.interval.excludes_zero() for ex in exs)
        i_only = sum(ex.mcnemar_p >= ALPHA and ex.interval.excludes_zero() for ex in exs)
        return p_only, i_only
    adj_all = [ex for b in allb for ex in per[b]["adj"]]
    vt_all = [ex for b in allb for _, ex in per[b]["vs_top"]]
    print("\nMcNemar p<0.05 but interval contains 0 / p>=0.05 but interval excludes 0:")
    print(f"  adjacent pairs: {disagree(adj_all)}  vs-#1 pairs: {disagree(vt_all)}")

    gaps = [round(100 * per[b]["adj"][0].mean_diff, 2) for b in allb]
    print(f"\n#1-#2 gaps <= 2.5 pts: {sum(g <= 2.5 for g in gaps)} of {len(gaps)}; "
          f"< 0.2: {sum(g < 0.2 for g in gaps)}; in [0.2, 2.5]: {sum(0.2 <= g <= 2.5 for g in gaps)}")

    print("\nPower check: min detectable gap at R=0.15, 80% power")
    for n in [89, 164, 300, 500, 1000, 2294, 5000, 14042]:
        print(f"  n={n}: {100*stats.min_detectable_difference(n, 0.15):.2f} pts")
    for d in [0.01, 0.02, 0.05]:
        print(f"  questions_needed(delta={d}): {stats.questions_needed(d, 0.15)}")


if __name__ == "__main__":
    main(sys.argv[1])
