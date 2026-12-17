"""Builds the result tables of the capstone report from the saved runs. No cluster needed.

Run from the repository root:  python analysis/make_tables.py
Writes analysis/tables/*.csv (one file per report table) and analysis/tables/tables.md.

Report table -> file
  IX   flow time and time after placement, 3 equal nodes (E1)     table09_equal_nodes.csv
  X    weight writes per run and LLM answer time (E1)               table10_weight_writes.csv
  XI   flow time and time after placement, 6 mixed nodes (E4)      table11_mixed_nodes.csv
  XII  load change on mixed nodes: where memory heavy jobs went     table12_mixed_placement.csv
       (text) run time and CPU use of those jobs by node type         table12b_mixed_runtime_by_node_type.csv
  XIII cloud LLMs in the offline test                               table13_cloud_llms.csv
  XIV  local LLMs in the offline test                               table14_local_llms.csv
  (text) time after placement for every scenario (E1 to E4)         after_placement_all.csv

Time after placement = flow time minus scheduling latency (created to placed), per run.
Each run contributes one value (its mean over jobs); tables show mean +/- std over runs.
"""
import csv, glob, json, statistics as st
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES, OUT = ROOT / "results", ROOT / "analysis" / "tables"
OUT.mkdir(parents=True, exist_ok=True)


def runs(tag, rename=None):
    p = RES / "pilot" / tag / "pilot_runs.csv"
    rows = [r for r in csv.DictReader(open(p, encoding="utf-8")) if r["status"] == "ok" and r["flow_mean_s"]]
    for r in rows:
        r["arm"] = rename or r["arm"]
    return rows


def ms(xs):
    return st.mean(xs), (st.stdev(xs) if len(xs) > 1 else 0.0)


def fmt(xs):
    m, s = ms(xs)
    return f"{m:.1f} +/- {s:.1f}"


def write(name, header, rows):
    with open(OUT / name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)
    md.append(f"### {name}\n\n| " + " | ".join(header) + " |\n|" + "---|" * len(header) + "\n" +
              "\n".join("| " + " | ".join(str(c) for c in r) + " |" for r in rows) + "\n")


def flow_after(rows, cond, wl, arm):
    sel = [r for r in rows if r["condition"] == cond and r["workload"] == wl and r["arm"] == arm]
    flow = [float(r["flow_mean_s"]) for r in sel]
    after = [float(r["flow_mean_s"]) - float(r["sched_latency_mean_s"] or 0) for r in sel]
    return flow, after


md = ["# Report tables (built by analysis/make_tables.py)\n"]
E1 = runs("eksB") + runs("eksB_qwen", "K3 Qwen")
E2 = runs("eksC")
E3 = runs("eksE4") + runs("eksE4_qwen", "K3 Qwen")
E4 = runs("eksH")

# ---- Table IX
arms = ["K0", "K1", "K2", "K3", "K3 Qwen"]
rows = []
for cond, wl, name in [("moderate", "L3", "Moderate, L3"), ("moderate", "conflict", "Moderate, conflict"),
                       ("competitive", "L3", "Competitive, L3"), ("competitive", "conflict", "Competitive, conflict")]:
    res = [flow_after(E1, cond, wl, a) for a in arms]
    rows.append([name, "flow"] + [fmt(f) for f, _ in res])
    rows.append(["", "after placement"] + [fmt(a) for _, a in res])
write("table09_equal_nodes.csv", ["Scenario", "Time", "K0", "K1", "K2", "K3 Ministral", "K3 Qwen"], rows)

# ---- Table X
rows = []
for cond, wl, name in [("moderate", "L3", "Moderate, L3"), ("moderate", "conflict", "Moderate, conflict"),
                       ("competitive", "L3", "Competitive, L3"), ("competitive", "conflict", "Competitive, conflict")]:
    def sel(a): return [r for r in E1 if r["condition"] == cond and r["workload"] == wl and r["arm"] == a]
    wr = [f"{st.mean(float(r['writes']) for r in sel(a)):.1f}" for a in ("K2", "K3", "K3 Qwen")]
    mean_lat = sorted(st.mean(float(r["llm_latency_s"]) for r in sel(a) if r["llm_latency_s"]) for a in ("K3", "K3 Qwen"))
    rows.append([name] + wr + [f"{mean_lat[0]:.2f} to {mean_lat[1]:.2f}"])
write("table10_weight_writes.csv", ["Scenario", "K2 writes", "K3 Ministral writes", "K3 Qwen writes",
                                    "LLM answer (s), mean of the faster model to mean of the slower model"], rows)

# ---- Table XI
rows = []
for wl, name in [("L3", "L3"), ("conflict", "Conflict"), ("shift", "Load change")]:
    res = [flow_after(E4, "relaxed", wl, a) for a in ["K0", "K1", "K2", "K3"]]
    rows.append([name, "flow"] + [fmt(f) for f, _ in res])
    rows.append(["", "after placement"] + [fmt(a) for _, a in res])
write("table11_mixed_nodes.csv", ["Workload", "Time", "K0", "K1", "K2", "K3"], rows)

# ---- Table XII (cluster A = runs 1 to 3, cluster B = runs 4 and 5; node types from notes/)
def shapes(fname):
    out = {}
    for line in open(ROOT / "notes" / fname, encoding="utf-8-sig"):
        p = line.split()
        if p and p[0].startswith("ip-") and p[-1] in ("cpu-rich", "balanced", "mem-rich"):
            out[p[0]] = p[-1]
    return out
SHAPE = {"A": shapes("eksH-nodes.txt"), "B": shapes("eksH-nodes-run4-5.txt")}
rows = []
for arm, name in [("K0", "K0 default"), ("K1", "K1 fixed"), ("K2", "K2 rule"), ("K3", "K3 LLM")]:
    base = "default" if arm == "K0" else "topsis"
    per = []
    for f in sorted(glob.glob(str(RES / base / "pilot_eksH" / "relaxed_shift" / arm / "*_run*.json"))):
        run = int(f.rsplit("_run", 1)[1].split(".")[0]); cl = "A" if run <= 3 else "B"
        jobs = [j for j in json.load(open(f, encoding="utf-8"))["jobs"] if j["level"] == "SM"]
        cnt = [sum(SHAPE[cl].get(j["node"]) == s for j in jobs) for s in ("cpu-rich", "balanced", "mem-rich")]
        rt = st.mean(float(j["execution_time_s"]) for j in jobs)
        per.append((run, cl, cnt, rt))
    flow = {int(r["run"]): float(r["flow_mean_s"]) for r in E4 if r["workload"] == "shift" and r["arm"] == arm}
    for run, cl, cnt, rt in per:
        rows.append([name, run, cl, " / ".join(map(str, cnt)), f"{rt:.1f}", f"{flow[run]:.1f}"])
rt_rows = []
for arm, name in [("K0", "K0 default"), ("K1", "K1 fixed"), ("K2", "K2 rule"), ("K3", "K3 LLM")]:
    base = "default" if arm == "K0" else "topsis"
    rt, cu = {}, {}
    for f in glob.glob(str(RES / base / "pilot_eksH" / "relaxed_shift" / arm / "*_run*.json")):
        run = int(f.rsplit("_run", 1)[1].split(".")[0]); cl = "A" if run <= 3 else "B"
        for j in json.load(open(f, encoding="utf-8"))["jobs"]:
            if j["level"] == "SM":
                s_ = SHAPE[cl][j["node"]]
                rt.setdefault(s_, []).append(float(j["execution_time_s"])); cu.setdefault(s_, []).append(float(j["cpu_utilization_cores"]))
    for s_ in ("cpu-rich", "balanced", "mem-rich"):
        rt_rows.append([name, s_, len(rt[s_]), f"{st.mean(rt[s_]):.1f}", f"{min(rt[s_]):.0f} to {max(rt[s_]):.0f}", f"{st.mean(cu[s_]):.2f}"])
write("table12b_mixed_runtime_by_node_type.csv", ["Setup", "Node type", "SM jobs (5 runs)", "Mean run time (s)",
                                                   "Run time range (s)", "Mean CPU used (cores)"], rt_rows)
write("table12_mixed_placement.csv", ["Setup", "Run", "Cluster", "SM jobs CPU-rich / balanced / memory-rich (of 20)",
                                      "Mean SM job run time (s)", "Flow time (s)"], rows)

# ---- Table XIII (offline cloud test, no seed, 5 repeats x 4 cases per temperature)
cloud = {}
for f in glob.glob(str(RES / "llm_eval" / "*_noseed_summary.csv")):
    for r in csv.DictReader(open(f, encoding="utf-8")):
        cloud.setdefault(r["model"], {})[float(r["temperature"])] = r
rows = []
for model, name in [("mistral.ministral-3-8b-instruct", "Ministral 3 8B"), ("qwen.qwen3-32b-v1:0", "Qwen3 32B")]:
    t = cloud[model]
    lat = [float(t[x]["latency_median_s"]) for x in t if x <= 1]
    rows.append([name, t[0.0]["sensible_rate"], f"{float(t[0.0]['max_weight_std_between_repeats']):.2f}",
                 f"{float(t[2.0]['max_weight_std_between_repeats']):.2f}", t[2.0]["valid_rate"],
                 f"{min(lat):.2f} to {max(lat):.2f}"])
write("table13_cloud_llms.csv", ["Model", "Sensible (temp 0)", "Spread at temp 0", "Spread at temp 2",
                                 "Valid (temp 2)", "Median answer time, temp 0 to 1 (s)"], rows)

# ---- Table XIV (local models in Ollama, prompt v1 and v2, 20 answers each = 280 answers)
loc = {}
for f in glob.glob(str(RES / "llm_eval_local" / "*_summary.csv")):
    for r in csv.DictReader(open(f, encoding="utf-8")):
        loc.setdefault(r["model"], {})[r.get("prompt") or "v1"] = r
rows = []
for model in ["qwen2.5:1.5b", "gemma2:2b", "qwen2.5:3b", "llama3.2:3b", "phi3.5", "mistral:7b", "qwen2.5:7b"]:
    v = loc[model]; lat = [float(v[p]["latency_median_s"]) for p in ("v1", "v2")]
    rows.append([model, f"{float(v['v1']['memory_gb']):.2f} GB", f"{min(lat):.2f} to {max(lat):.2f}",
                 v["v1"]["sensible_rate"], v["v2"]["sensible_rate"]])
write("table14_local_llms.csv", ["Model", "Memory", "Median answer (s)", "Sensible v1", "Sensible v2"], rows)

# ---- time after placement in every scenario (numbers quoted in Sections V-B to V-D)
rows = []
for exp, data, arms_ in [("E1", E1, arms), ("E2", E2, arms[:4]), ("E3", E3, arms), ("E4", E4, arms[:4])]:
    for cond, wl in sorted({(r["condition"], r["workload"]) for r in data}):
        for a in arms_:
            f, af = flow_after(data, cond, wl, a)
            if f:
                rows.append([exp, cond, wl, a, len(f), fmt(f), fmt(af)])
write("after_placement_all.csv", ["Experiment", "Condition", "Workload", "Setup", "Runs", "Flow (s)", "After placement (s)"], rows)

(OUT / "tables.md").write_text("\n".join(md), encoding="utf-8")
print("wrote", sorted(p.name for p in OUT.iterdir()))
