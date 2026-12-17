"""DEC7: significance tests for the cloud pilots (eksB, eksC, eksE4, eksH, plus the Qwen K3 runs).

Unit of analysis = one run (the run's mean job flow time), so n = runs per arm.
For each scenario we compare K0 vs K1/K2/K3/K3q, K1 vs K2, K1 vs K3, K2 vs K3.
Tests: Welch t test and Mann-Whitney U (two sided), effect size Cohen's d and Cliff's delta.
Both p values (Welch and Mann-Whitney) are Holm adjusted across all comparisons.
Note: with n = 3 the smallest possible Mann-Whitney p is 0.10, with n = 5 it is 0.008, so after Holm
over 76 comparisons no Mann-Whitney p can reach 0.05. The report therefore uses the Holm adjusted
Welch p as the significance test (column "verdict") and also gives the older rule used before Dec 9
(Holm Welch p < 0.05 and unadjusted Mann-Whitney p < 0.05) in column "verdict_old_rule".
These outputs are Appendix A and Table XV of the report.

Usage (from the repository root): python analysis/stats_tests.py
Needs: pip install scipy
"""
import csv, itertools, math, statistics as st
from pathlib import Path
from scipy import stats

HERE = Path(__file__).resolve().parent.parent
PILOT = HERE / "results" / "pilot"
OUT = HERE / "analysis"
GROUPS = [  # (label, main tag, qwen tag or None)
    ("eksB (3 equal nodes, 5 runs)", "eksB", "eksB_qwen"),
    ("eksC (3 equal nodes, relaxed, 3 runs)", "eksC", None),
    ("E4 (3 equal nodes, load change, 8 runs)", "eksE4", "eksE4_qwen"),
    ("eksH (6 mixed nodes, 5 runs, 2 clusters)", "eksH", None),
]
PAIRS = [("K0", "K1"), ("K0", "K2"), ("K0", "K3"), ("K0", "K3q"),
         ("K1", "K2"), ("K1", "K3"), ("K2", "K3"), ("K3", "K3q")]


def load(tag, rename=None):
    data = {}
    f = PILOT / tag / "pilot_runs.csv"
    if not f.exists():
        return data
    for r in csv.DictReader(open(f, encoding="utf-8")):
        if r.get("status") != "ok" or not r.get("flow_mean_s"):
            continue
        arm = rename or r["arm"]
        data.setdefault((r["condition"], r["workload"]), {}).setdefault(arm, []).append(float(r["flow_mean_s"]))
    return data


def cohen_d(a, b):
    sa, sb = st.stdev(a), st.stdev(b)
    sp = math.sqrt(((len(a) - 1) * sa ** 2 + (len(b) - 1) * sb ** 2) / (len(a) + len(b) - 2))
    return (st.mean(a) - st.mean(b)) / sp if sp > 0 else float("inf") * (1 if st.mean(a) > st.mean(b) else -1)


def cliff(a, b):
    gt = sum(x > y for x in a for y in b)
    lt = sum(x < y for x in a for y in b)
    return (gt - lt) / (len(a) * len(b))


def holm(ps):
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    adj, running = [0.0] * len(ps), 0.0
    for k, i in enumerate(order):
        running = max(running, min(1.0, (len(ps) - k) * ps[i]))
        adj[i] = running
    return adj


rows = []
for label, tag, qtag in GROUPS:
    data = load(tag)
    if qtag:
        for key, arms in load(qtag, rename="K3q").items():
            data.setdefault(key, {}).update(arms)
    for (cond, wl), arms in sorted(data.items()):
        for x, y in PAIRS:
            if x not in arms or y not in arms:
                continue
            a, b = arms[x], arms[y]
            t = stats.ttest_ind(a, b, equal_var=False)
            u = stats.mannwhitneyu(a, b, alternative="two-sided")
            rows.append({
                "group": label, "condition": cond, "workload": wl, "compare": f"{x} vs {y}",
                "n": f"{len(a)}/{len(b)}", "mean_a": round(st.mean(a), 2), "mean_b": round(st.mean(b), 2),
                "diff_s": round(st.mean(a) - st.mean(b), 2),
                "diff_pct": round(100 * (st.mean(a) - st.mean(b)) / st.mean(b), 1),
                "welch_p": float(t.pvalue) if not math.isnan(t.pvalue) else 1.0,
                "mw_p": float(u.pvalue), "cohen_d": round(cohen_d(a, b), 2), "cliff_delta": round(cliff(a, b), 2),
            })

for key in ("welch_p", "mw_p"):
    for r, p in zip(rows, holm([r[key] for r in rows])):
        r[key + "_holm"] = p
for r in rows:
    r["verdict"] = ("significant (Holm Welch)" if r["welch_p_holm"] < 0.05 else
                    "significant before correction only" if r["welch_p"] < 0.05 else "no significant difference")
    r["verdict_old_rule"] = ("significant" if r["welch_p_holm"] < 0.05 and r["mw_p"] < 0.05 else
                             "significant before correction" if r["welch_p"] < 0.05 else "no significant difference")
    for k in ("welch_p", "mw_p", "welch_p_holm", "mw_p_holm"):
        r[k] = round(r[k], 4)

OUT.mkdir(exist_ok=True)
with open(OUT / "stats_tests.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]))
    w.writeheader(); w.writerows(rows)

lines = ["# Significance tests (flow time, one value per run)", "",
         f"{len(rows)} comparisons. Welch t test and Mann-Whitney U, two sided. Holm adjusted over all {len(rows)}.",
         "Verdict = Holm adjusted Welch p < 0.05. Both tests are Holm adjusted (Holm p and Holm MW p columns).",
         "With 5 runs per setup no Holm adjusted Mann-Whitney p can be below 0.05 (smallest possible is about 0.6).",
         "Negative diff = the first arm is faster.", ""]
for label in dict.fromkeys(r["group"] for r in rows):
    lines += [f"## {label}", "", "| Scenario | Compare | n | Means (s) | Diff | Welch p | Holm p | MW p | Holm MW p | Cohen d | Cliff | Verdict |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if r["group"] == label:
            lines.append(f"| {r['condition']} {r['workload']} | {r['compare']} | {r['n']} | {r['mean_a']} vs {r['mean_b']} | "
                         f"{r['diff_s']:+} s ({r['diff_pct']:+}%) | {r['welch_p']} | {r['welch_p_holm']} | {r['mw_p']} | {r['mw_p_holm']} | "
                         f"{r['cohen_d']} | {r['cliff_delta']} | {r['verdict']} |")
    lines.append("")
(OUT / "stats_tests.md").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
print(f"Saved {OUT / 'stats_tests.csv'} and stats_tests.md")
