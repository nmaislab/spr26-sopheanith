"""Makes the report figures from the Dec7 results. Run from the Dec7 folder:
    python figures\\make_figures.py
Writes PNGs and CSV tables into figures\\."""
import csv, glob, json, statistics as st
from datetime import datetime
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
RES, OUT = ROOT / "results", ROOT / "figures"
TXT, TXT2, GRID = "#191919", "#666666", "#e6e6e6"
SER = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]  # validated default categorical order
plt.rcParams.update({"font.size": 10, "text.color": TXT, "axes.labelcolor": TXT2, "xtick.color": TXT2,
                     "ytick.color": TXT2, "axes.edgecolor": GRID, "axes.spines.top": False,
                     "axes.spines.right": False, "figure.dpi": 200, "savefig.bbox": "tight"})

def runs(tag):
    p = RES / "pilot" / tag / "pilot_runs.csv"
    return list(csv.DictReader(open(p, encoding="utf-8"))) if p.exists() else []

def stats(rows, cond, wl, arm, field="flow_mean_s"):
    v = [float(r[field]) for r in rows if r["condition"] == cond and r["workload"] == wl and r["arm"] == arm and r.get(field)]
    return (st.mean(v), st.stdev(v) if len(v) > 1 else 0.0, len(v)) if v else (None, None, 0)

ARMS = ["K0 default", "K1 fixed", "K2 rule", "K3 Ministral", "K3 Qwen"]
def arm_rows(main, qwen, cond, wl, field="flow_mean_s"):
    out = [stats(main, cond, wl, a, field) for a in ["K0", "K1", "K2", "K3"]]
    out.append(stats(qwen, cond, wl, "K3", field) if qwen else (None, None, 0))
    return out

# ---------------- Paper Fig. 3: flow time by setup, small multiples
B, BQ, C, E, EQ = runs("eksB"), runs("eksB_qwen"), runs("eksC"), runs("eksE4"), runs("eksE4_qwen")
panels = [("Moderate, L3 (5 runs)", B, BQ, "moderate", "L3"), ("Competitive, L3 (5 runs)", B, BQ, "competitive", "L3"),
          ("Relaxed, L3 (3 runs)", C, None, "relaxed", "L3"), ("Load change mid-run (8 runs)", E, EQ, "moderate", "shift"),
          ("Moderate, conflict mix (5 runs)", B, BQ, "moderate", "conflict"), ("Competitive, conflict mix (5 runs)", B, BQ, "competitive", "conflict"),
          ("Relaxed, L1 (3 runs)", C, None, "relaxed", "L1"), ("Relaxed, L2 (3 runs)", C, None, "relaxed", "L2")]
table = []
fig, axes = plt.subplots(2, 4, figsize=(13, 6.2))
for ax, (title, main, q, cond, wl) in zip(axes.flat, panels):
    vals = arm_rows(main, q, cond, wl)
    for i, (m, s, n) in enumerate(vals):
        if m is None:
            continue
        ax.bar(i, m, width=0.78, color=SER[i], edgecolor="white", linewidth=1)
        ax.errorbar(i, m, yerr=s, color=TXT, capsize=3, linewidth=1)
        table.append({"scenario": title, "arm": ARMS[i], "flow_mean_s": round(m, 1), "std_s": round(s, 1), "runs": n})
    ax.set_title(title, fontsize=10, color=TXT, loc="left")
    ax.set_xticks([])
    ax.yaxis.grid(True, color=GRID, linewidth=0.6); ax.set_axisbelow(True)
    ax.set_ylim(0, max(m + s for m, s, n in vals if m is not None) * 1.18)
axes[0, 0].set_ylabel("Job flow time (s)"); axes[1, 0].set_ylabel("Job flow time (s)")
handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in SER]
fig.legend(handles, ARMS, loc="upper center", ncol=5, frameon=False, bbox_to_anchor=(0.5, 1.03))
fig.text(0.5, -0.02, "Mean of per-run average flow time (job created to finished), error bars = std across runs. AWS EKS, 3 x m5.xlarge. Qwen was only run in the pressure and load change tests.",
         ha="center", color=TXT2, fontsize=9)
fig.tight_layout()
fig.savefig(OUT / "fig3_flow_time.png"); plt.close(fig)
with open(OUT / "fig3_flow_time.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(table[0])); w.writeheader(); w.writerows(table)

# ---------------- Paper Fig. 4: the gap to K0 is the pickup delay
scen = [("Moderate\nL3", B, "moderate", "L3"), ("Competitive\nL3", B, "competitive", "L3"), ("Moderate\nconflict", B, "moderate", "conflict"),
        ("Competitive\nconflict", B, "competitive", "conflict"), ("Relaxed\nL1", C, "relaxed", "L1"), ("Relaxed\nL2", C, "relaxed", "L2"),
        ("Relaxed\nL3", C, "relaxed", "L3"), ("Load\nchange", E, "moderate", "shift")]
gap_rows, fg, lg = [], [], []
for name, rows, cond, wl in scen:
    k0f, k1f = stats(rows, cond, wl, "K0")[0], stats(rows, cond, wl, "K1")[0]
    k0l, k1l = stats(rows, cond, wl, "K0", "sched_latency_mean_s")[0], stats(rows, cond, wl, "K1", "sched_latency_mean_s")[0]
    fg.append(k1f - k0f); lg.append(k1l - k0l)
    gap_rows.append({"scenario": name.replace("\n", " "), "flow_gap_K1_minus_K0_s": round(k1f - k0f, 2), "latency_gap_K1_minus_K0_s": round(k1l - k0l, 2)})
fig, ax = plt.subplots(figsize=(9, 3.8))
x = range(len(scen)); wbar = 0.38
ax.bar([i - wbar / 2 for i in x], fg, width=wbar - 0.02, color=SER[0], label="Flow time gap (K1 minus K0)")
ax.bar([i + wbar / 2 for i in x], lg, width=wbar - 0.02, color=SER[1], label="Scheduling latency gap (K1 minus K0)")
ax.set_xticks(list(x)); ax.set_xticklabels([s[0] for s in scen], fontsize=9)
ax.axhline(0, color=TXT2, linewidth=0.8)
ax.set_ylabel("Seconds per job"); ax.yaxis.grid(True, color=GRID, linewidth=0.6); ax.set_axisbelow(True)
ax.legend(frameon=False, loc="upper left")
ax.set_title("TOPSIS (K1) vs default (K0): the time gap comes from when jobs get picked up", fontsize=10, loc="left")
fig.savefig(OUT / "fig4_pickup_gap.png"); plt.close(fig)
with open(OUT / "fig4_pickup_gap.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(gap_rows[0])); w.writeheader(); w.writerows(gap_rows)

# ---------------- Paper Fig. 7: temperature test
temps, tab3 = [0, 0.5, 1, 1.5, 2], []
series = {}
for f in sorted(glob.glob(str(RES / "llm_eval" / "*_noseed_summary.csv"))):
    for r in csv.DictReader(open(f, encoding="utf-8")):
        name = "Ministral 3 8B" if "ministral" in r["model"] else "Qwen3 32B"
        ok, n = (int(x) for x in r["sensible_rate"].split("/"))
        vok, vn = (int(x) for x in r["valid_rate"].split("/"))
        series.setdefault(name, {})[float(r["temperature"])] = (ok / n, float(r["max_weight_std_between_repeats"]), vok / vn, float(r["latency_median_s"]))
        tab3.append({"model": name, "temperature": float(r["temperature"]), "sensible": r["sensible_rate"], "valid": r["valid_rate"],
                     "repeat_spread": r["max_weight_std_between_repeats"], "latency_median_s": r["latency_median_s"], "latency_p95_s": r["latency_p95_s"]})
fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.6))
for i, (name, d) in enumerate(sorted(series.items())):
    t = sorted(d)
    a1.plot(t, [100 * d[k][0] for k in t], color=SER[i], linewidth=2, marker="o", markersize=5, label=name)
    a2.plot(t, [d[k][1] for k in t], color=SER[i], linewidth=2, marker="o", markersize=5, label=name)
a1.set_title("Sensible answers", fontsize=10, loc="left"); a1.set_ylabel("% of checks passed"); a1.set_ylim(0, 105)
a2.set_title("Repeat spread (higher = less consistent)", fontsize=10, loc="left"); a2.set_ylabel("Largest weight std across 5 repeats"); a2.set_ylim(0, 0.45)
for a in (a1, a2):
    a.set_xlabel("Temperature"); a.set_xticks(temps); a.yaxis.grid(True, color=GRID, linewidth=0.6); a.set_axisbelow(True)
a1.legend(frameon=False, loc="lower left")
fig.text(0.5, -0.04, "4 cluster cases x 5 repeats per temperature, no seed, Amazon Bedrock. Ministral at t=2: 4 of 20 answers invalid (negative weights), rejected by the advisor's check.",
         ha="center", color=TXT2, fontsize=8.5)
fig.tight_layout(); fig.savefig(OUT / "fig7_temperature.png"); plt.close(fig)
tab3.sort(key=lambda r: (r["model"], r["temperature"]))
with open(OUT / "fig7_temperature.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(tab3[0])); w.writeheader(); w.writerows(tab3)

# ---------------- Paper Fig. 5: weights over time during the load change (run 1)
def weight_trace(path):
    cur, t, cpu, mem, bal = [0.2] * 5, [], [], [], []
    for line in open(path, encoding="utf-8"):
        r = json.loads(line)
        if "snapshot" not in r:
            continue
        if r.get("written") and r.get("new"):
            cur = r["new"]
        ts = datetime.fromisoformat(r["snapshot"]["time"]).timestamp()
        t.append(ts); cpu.append(cur[2]); mem.append(cur[3]); bal.append(cur[4])
    return t, cpu, mem, bal
fig, axs = plt.subplots(1, 2, figsize=(11, 3.6), sharey=True)
for ax, arm, label in zip(axs, ["K2", "K3"], ["K2 rule", "K3 LLM (Ministral)"]):
    res = glob.glob(str(RES / "topsis" / "pilot_eksE4" / "moderate_shift" / arm / "*run1.json"))[0]
    ex = json.load(open(res, encoding="utf-8"))["experiment"]
    t0 = datetime.fromisoformat(ex["submitted_at"]).timestamp()
    ts = datetime.fromisoformat(ex["shift_submitted_at"]).timestamp() - t0
    te = datetime.fromisoformat(ex["ended_at"]).timestamp() - t0
    t, cpu, mem, bal = weight_trace(RES / "advisor" / f"pilot_eksE4_moderate_shift_r1_{arm}.jsonl")
    t = [x - t0 for x in t]
    keep = [i for i, x in enumerate(t) if -60 <= x <= te + 5]
    for ys, c, name in ((cpu, SER[0], "free_cpu"), (mem, SER[1], "free_memory"), (bal, SER[2], "balance")):
        ax.step([t[i] for i in keep], [ys[i] for i in keep], where="post", color=c, linewidth=2, label=name)
    ax.axvline(0, color=TXT2, linewidth=0.8, linestyle="--"); ax.axvline(ts, color=TXT2, linewidth=0.8, linestyle="--")
    ax.text(2, 0.66, "memory heavy\njobs sent", fontsize=8, color=TXT2); ax.text(ts + 2, 0.66, "CPU heavy\njobs sent", fontsize=8, color=TXT2)
    ax.set_title(label, fontsize=10, loc="left"); ax.set_xlabel("Seconds from first job submitted")
    ax.yaxis.grid(True, color=GRID, linewidth=0.6); ax.set_axisbelow(True); ax.set_ylim(0, 0.75)
axs[0].set_ylabel("Weight in the ConfigMap")
h, l = axs[0].get_legend_handles_labels(); fig.legend(h, l, loc="upper center", ncol=3, frameon=False, bbox_to_anchor=(0.5, 1.06))
fig.text(0.5, -0.04, "Load change test, run 1. Weights after smoothing, as the scheduler sees them. Negative time = 45 s warmup before the jobs.",
         ha="center", color=TXT2, fontsize=8.5)
fig.tight_layout(); fig.savefig(OUT / "fig5_weights_over_time.png"); plt.close(fig)
# ---------------- Paper Fig. 6 (DEC7 eksH): 6 mixed nodes, flow time + where memory heavy jobs went
SHAPE = {}
for nf in ("eksH-nodes.txt", "eksH-nodes-run4-5.txt"):
    f = ROOT / "notes" / nf
    if f.exists():
        for line in open(f, encoding="utf-8-sig"):
            parts = line.split()
            if parts and parts[0].startswith("ip-") and parts[-1] in ("cpu-rich", "balanced", "mem-rich"):
                SHAPE[parts[0]] = parts[-1]
H = runs("eksH")
if H and SHAPE:
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 3.9), gridspec_kw={"width_ratios": [1.15, 1]})
    wls = [("L3", "L3"), ("conflict", "Conflict mix"), ("shift", "Load change")]
    arms4 = ["K0", "K1", "K2", "K3"]; names4 = ["K0 default", "K1 fixed", "K2 rule", "K3 LLM (Ministral)"]
    t5 = []
    for gi, (wl, wname) in enumerate(wls):
        for ai, arm in enumerate(arms4):
            m, s, n = stats(H, "relaxed", wl, arm)
            x = gi * 5 + ai
            a1.bar(x, m, width=0.82, color=SER[ai], edgecolor="white", linewidth=1, label=names4[ai] if gi == 0 else None)
            a1.errorbar(x, m, yerr=s, color=TXT, capsize=3, linewidth=1)
            t5.append({"workload": wname, "arm": names4[ai], "flow_mean_s": round(m, 1), "std_s": round(s, 1), "runs": n})
    a1.set_xticks([1.5, 6.5, 11.5]); a1.set_xticklabels([w for _, w in wls])
    a1.set_ylabel("Job flow time (s)"); a1.yaxis.grid(True, color=GRID, linewidth=0.6); a1.set_axisbelow(True)
    a1.set_title("Flow time on 6 mixed nodes (5 runs)", fontsize=10, loc="left")
    a1.legend(frameon=False, fontsize=8, ncol=2, loc="upper right")
    # where the 20 memory heavy jobs (SM) went per run, averaged over 5 runs
    shapes = [("cpu-rich", "#d4d4d4", "CPU rich (8 GB)"), ("balanced", "#9a9a9a", "Balanced (16 GB)"), ("mem-rich", "#4a4a4a", "Memory rich (32 GB)")]
    for ai, arm in enumerate(arms4):
        base = "default" if arm == "K0" else "topsis"
        cnt = {k: 0 for k, _, _ in shapes}; ex = []; nrun = 0
        for f in glob.glob(str(RES / base / "pilot_eksH" / "relaxed_shift" / arm / "*.json")):
            nrun += 1
            for j in json.load(open(f, encoding="utf-8"))["jobs"]:
                if j["level"] == "SM":
                    cnt[SHAPE.get(j["node"], "?")] = cnt.get(SHAPE.get(j["node"], "?"), 0) + 1
                    ex.append(j["execution_time_s"])
        left = 0
        y = len(arms4) - 1 - ai
        for k, c, lab in shapes:
            v = cnt[k] / max(nrun, 1)
            a2.barh(y, v, left=left, color=c, edgecolor="white", linewidth=2, height=0.62, label=lab if ai == 0 else None)
            left += v
        a2.text(20.4, y, f"run time {st.mean(ex):.0f} s", va="center", fontsize=8.5, color=TXT)
        t5.append({"workload": "Load change, memory heavy jobs", "arm": names4[ai],
                   **{f"jobs_on_{k}": round(cnt[k] / max(nrun, 1), 1) for k, _, _ in shapes}, "run_time_s": round(st.mean(ex), 1)})
    a2.set_yticks(range(len(arms4))); a2.set_yticklabels(list(reversed(names4)))
    a2.set_xlim(0, 26); a2.set_xticks([0, 5, 10, 15, 20]); a2.set_xlabel("Memory heavy jobs per run (of 20)")
    a2.set_title("Load change: where the memory heavy jobs went", fontsize=10, loc="left")
    a2.legend(frameon=False, fontsize=8, ncol=3, loc="upper center", bbox_to_anchor=(0.42, -0.2))
    fig.text(0.5, -0.12, "AWS EKS, 2 x c5.xlarge, 2 x m5.xlarge, 2 x r5.xlarge (4 CPU each). Memory heavy jobs ask for 100m CPU but use about 0.5 cores, "
             "so packing them on the 32 GB nodes slows them down. Two clusters (runs 1 to 3, runs 4 and 5).", ha="center", color=TXT2, fontsize=8.5)
    fig.tight_layout(); fig.savefig(OUT / "fig6_mixed_nodes.png"); plt.close(fig)
    keys = list(dict.fromkeys(k for r in t5 for k in r))
    with open(OUT / "fig6_mixed_nodes.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(t5)

print("done:", sorted(p.name for p in OUT.iterdir()))
