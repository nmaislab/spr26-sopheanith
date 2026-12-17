"""DEC1 pilot report: K0 vs K1 vs K2 vs K3 for every scenario.

    python pilot_report.py --tag dec1B
    python pilot_report.py --tag dec1A --tag dec1B      # several pilots together

Reads results/pilot/<tag>/manifest.jsonl, the job results and the advisor logs.
Result files are only read. Writes, in results/pilot/<tag>/ (first tag):
    pilot_runs.csv     one row per run (every metric)
    pilot_summary.csv  one row per scenario and arm (mean and std over runs)
    pilot_report.md    the tables below, ready to paste

Metrics (the six the professor asked for):
  waiting time     job created -> container started (s)    mean and p95 per run
  completion time  job created -> container finished (s)   mean and p95 = job flow time (MAIN RESULT)
  throughput       jobs finished per minute, and makespan (first created -> last finished)
  node utilization requested CPU and memory per node during the run (from the advisor looks,
                   includes the background reserve pods), the spread between nodes, and real
                   CPU use from kubectl top
  overhead         scheduling latency (created -> PodScheduled), TOPSIS decision time,
                   advisor look time, weight writes, LLM answer time and LLM failures
  failures         failed + never scheduled + missing jobs, with the Kubernetes reasons
Kubernetes timestamps are whole seconds, so differences under about 1 s per job are noise.
"Clear" in the comparison = the gap is bigger than 2 x the run-to-run std of both arms
(needs at least 2 runs per arm). It is a quick screen, not a statistics test.
"""
import argparse
import csv
import json
import statistics
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARM_ORDER = ["K0", "K1", "K2", "K3"]
PAD_S = 16  # one advisor look (15 s) plus a little
COND_ORDER = ["relaxed", "moderate", "competitive"]


def epoch(iso_text):
    return datetime.fromisoformat(iso_text).timestamp() if iso_text else None


def g(summary, key, stat="mean"):
    s = summary.get(key)
    return s.get(stat) if isinstance(s, dict) else None


def advisor_metrics(path, t0, t1):
    """Looks, writes, LLM numbers and requested utilization while the jobs ran."""
    out = {"looks": 0, "writes": 0}
    if not path or not path.exists():
        return out
    reads, writes_ms, lat, util_cpu, util_mem, spread, decided = [], [], [], [], [], [], Counter()
    llm_calls = llm_fail = 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        snap = r.get("snapshot")
        if not snap:
            continue
        t = snap.get("epoch_ms", 0) / 1000
        # include the look just before the jobs went in: it set the weights the jobs were placed with
        if t0 and t1 and not (t0 - PAD_S <= t <= t1 + 1):
            continue
        out["looks"] += 1
        reads.append(snap.get("read_ms"))
        if r.get("written"):
            out["writes"] += 1
            writes_ms.append(r.get("write_ms"))
        if "llm" in r:
            llm_calls += 1
            lat.append(r["llm"].get("latency_s"))
            if not r["llm"].get("valid"):
                llm_fail += 1
        if r.get("decided_by"):
            decided[r["decided_by"]] += 1
        nodes = [d for d in snap["nodes"].values() if d.get("ready")]
        if nodes:
            c = [d["req_cpu_util"] for d in nodes]
            m = [d["req_mem_util"] for d in nodes]
            util_cpu.append(statistics.fmean(c))
            util_mem.append(statistics.fmean(m))
            avg = [(a + b) / 2 for a, b in zip(c, m)]
            spread.append(max(avg) - min(avg))

    def mean(v):
        v = [x for x in v if x is not None]
        return round(statistics.fmean(v), 4) if v else None
    out.update({"advisor_read_ms": mean(reads), "write_ms": mean(writes_ms),
                "req_cpu_util": mean(util_cpu), "req_mem_util": mean(util_mem), "node_spread": mean(spread),
                "llm_calls": llm_calls, "llm_failures": llm_fail, "llm_latency_s": mean(lat),
                "decided_by": dict(decided)})
    return out


def run_row(rec):
    res = HERE / rec["result_json"]
    row = {k: rec.get(k) for k in ("tag", "condition", "workload", "arm", "run", "jobs", "status")}
    if not res.exists():
        row["status"] = rec.get("status") or "missing"
        row["error"] = rec.get("error")
        return row
    d = json.loads(res.read_text(encoding="utf-8"))
    s, e = d["summary"], d["experiment"]
    t0, t1 = epoch(e.get("submitted_at")), epoch(e.get("ended_at"))
    cpu_pct = (d.get("usage_summary") or {}).get("node_cpu_pct") or {}
    real = [v["mean"] for v in cpu_pct.values()]
    row.update({
        "wait_mean_s": g(s, "waiting_time_s"), "wait_p95_s": g(s, "waiting_time_s", "p95"),
        "flow_mean_s": g(s, "completion_time_s"), "flow_p95_s": g(s, "completion_time_s", "p95"),
        "exec_mean_s": g(s, "execution_time_s"),
        "makespan_s": s.get("makespan_s"), "throughput_per_min": s.get("throughput_jobs_per_min"),
        "sched_latency_mean_s": g(s, "scheduling_latency_s"),
        "decision_median_ms": g(s, "decision_ms", "median"),
        "failed": s.get("jobs_failed", 0), "never_scheduled": s.get("jobs_never_scheduled", 0),
        "missing": s.get("jobs_missing", 0),
        "fail_reasons": json.dumps(s.get("fail_reasons") or {}),
        "timed_out": e.get("timed_out"),
        "nodes": json.dumps(s.get("node_distribution") or {}),
        "real_cpu_pct_mean": round(statistics.fmean(real), 2) if real else None,
        "weights_versions": len(s.get("weights_used") or {}),
    })
    row["failures_total"] = (row["failed"] or 0) + (row["never_scheduled"] or 0) + (row["missing"] or 0)
    adv_path = HERE / rec["advisor_log"] if rec.get("advisor_log") else None
    a = advisor_metrics(adv_path, t0, t1)
    a["decided_by"] = json.dumps(a.get("decided_by") or {})
    row.update(a)
    return row


METRICS = ["flow_mean_s", "flow_p95_s", "wait_mean_s", "wait_p95_s", "makespan_s", "throughput_per_min",
           "sched_latency_mean_s", "decision_median_ms", "failures_total", "req_cpu_util", "req_mem_util",
           "node_spread", "real_cpu_pct_mean", "writes", "llm_latency_s", "llm_failures", "advisor_read_ms"]


def mean_std(vals):
    v = [x for x in vals if isinstance(x, (int, float))]
    if not v:
        return None, None
    return statistics.fmean(v), (statistics.stdev(v) if len(v) > 1 else None)


def f(x, nd=2):
    return "-" if x is None else f"{x:.{nd}f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", action="append", required=True)
    args = ap.parse_args()

    latest = {}
    for tag in args.tag:
        man = HERE / "results" / "pilot" / tag / "manifest.jsonl"
        if not man.exists():
            raise SystemExit(f"no manifest at {man}")
        for line in man.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r.get("type") == "run":
                latest[(tag, r["condition"], r["workload"], r["arm"], r["run"])] = r  # last try wins
    rows = [run_row(r) for r in latest.values()]
    out_dir = HERE / "results" / "pilot" / args.tag[0]

    keys = list(dict.fromkeys(k for r in rows for k in r))
    with (out_dir / "pilot_runs.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)

    groups = defaultdict(list)
    for r in rows:
        if r.get("flow_mean_s") is not None:
            groups[(r["condition"], r["workload"], r["arm"])].append(r)
    summary = []
    for (c, wl, arm), rs in groups.items():
        row = {"condition": c, "workload": wl, "arm": arm, "runs": len(rs)}
        for m in METRICS:
            mu, sd = mean_std(r.get(m) for r in rs)
            row[m] = None if mu is None else round(mu, 4)
            row[m + "_std"] = None if sd is None else round(sd, 4)
        row["fail_reasons"] = json.dumps(sum((Counter(json.loads(r["fail_reasons"])) for r in rs), Counter()))
        row["nodes_run1"] = rs[0].get("nodes")
        summary.append(row)
    summary.sort(key=lambda r: (COND_ORDER.index(r["condition"]) if r["condition"] in COND_ORDER else 9,
                                r["workload"], ARM_ORDER.index(r["arm"])))
    if summary:
        with (out_dir / "pilot_summary.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(summary[0]))
            w.writeheader()
            w.writerows(summary)

    # ---------------- markdown report
    md = [f"# Pilot report: {', '.join(args.tag)}", "",
          f"{len(rows)} runs ({sum(1 for r in rows if r.get('flow_mean_s') is not None)} with results). "
          "Times in seconds, mean over runs (± std). Flow = job created to finished.", ""]
    scen = sorted({(r["condition"], r["workload"]) for r in summary},
                  key=lambda x: (COND_ORDER.index(x[0]) if x[0] in COND_ORDER else 9, x[1]))
    md += ["## Main result: job flow time (completion time)", "",
           "| Scenario | " + " | ".join(ARM_ORDER) + " | K2 vs K1 | K3 vs K1 | K3 vs K2 | Best vs K0 |",
           "|---|" + "---|" * (len(ARM_ORDER) + 4)]
    by = {(r["condition"], r["workload"], r["arm"]): r for r in summary}

    def cmp(a, b):
        ra, rb = by.get(a), by.get(b)
        if not ra or not rb or not rb["flow_mean_s"]:
            return "-"
        d = (ra["flow_mean_s"] - rb["flow_mean_s"]) / rb["flow_mean_s"] * 100
        sa, sb = ra.get("flow_mean_s_std"), rb.get("flow_mean_s_std")
        if sa is None or sb is None:
            tag = " (1 run)"
        else:
            tag = " clear" if abs(ra["flow_mean_s"] - rb["flow_mean_s"]) > 2 * max(sa, sb) else " noise"
        return f"{d:+.1f}%{tag}"
    for c, wl in scen:
        cells = []
        for arm in ARM_ORDER:
            r = by.get((c, wl, arm))
            cells.append("-" if not r else f"{f(r['flow_mean_s'], 1)} ± {f(r['flow_mean_s_std'], 1)}")
        topsis = [by.get((c, wl, a)) for a in ("K1", "K2", "K3") if by.get((c, wl, a))]
        best = min(topsis, key=lambda r: r["flow_mean_s"])["arm"] if topsis else None
        md.append(f"| {c} {wl} | " + " | ".join(cells) + f" | {cmp((c, wl, 'K2'), (c, wl, 'K1'))} | "
                  f"{cmp((c, wl, 'K3'), (c, wl, 'K1'))} | {cmp((c, wl, 'K3'), (c, wl, 'K2'))} | "
                  f"{(best + ' ' + cmp((c, wl, best), (c, wl, 'K0'))) if best else '-'} |")
    md += ["", "Negative % = faster than the arm it is compared with.", ""]

    md += ["## All metrics per scenario and arm", "",
           "| Scenario | Arm | Runs | Flow mean | Flow p95 | Wait mean | Wait p95 | Makespan | Jobs/min | "
           "Sched latency | Decision ms | Failures | Req CPU | Req mem | Node spread | Weight writes | LLM s | LLM fails |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in summary:
        md.append(f"| {r['condition']} {r['workload']} | {r['arm']} | {r['runs']} | {f(r['flow_mean_s'], 1)} | "
                  f"{f(r['flow_p95_s'], 1)} | {f(r['wait_mean_s'], 1)} | {f(r['wait_p95_s'], 1)} | "
                  f"{f(r['makespan_s'], 1)} | {f(r['throughput_per_min'], 1)} | {f(r['sched_latency_mean_s'])} | "
                  f"{f(r['decision_median_ms'])} | {f(r['failures_total'], 1)} | {f(r['req_cpu_util'])} | "
                  f"{f(r['req_mem_util'])} | {f(r['node_spread'])} | {f(r['writes'], 1)} | "
                  f"{f(r['llm_latency_s'])} | {f(r['llm_failures'], 1)} |")
    bad = [r for r in rows if r.get("status") != "ok" or (r.get("failures_total") or 0) > 0]
    md += ["", "## Failures and problem runs", ""]
    if not bad:
        md.append("None: every run finished and every job succeeded.")
    for r in bad:
        md.append(f"- {r['condition']} {r['workload']} run {r['run']} {r['arm']}: status {r.get('status')}, "
                  f"failures {r.get('failures_total')}, reasons {r.get('fail_reasons')}, error {r.get('error')}")
    md += ["", "## Where jobs went (run 1)", ""]
    for r in summary:
        md.append(f"- {r['condition']} {r['workload']} {r['arm']}: {r['nodes_run1']}")
    text = "\n".join(md) + "\n"
    (out_dir / "pilot_report.md").write_text(text, encoding="utf-8")
    print(text)
    print(f"Saved {out_dir / 'pilot_runs.csv'}, pilot_summary.csv, pilot_report.md")


if __name__ == "__main__":
    main()
