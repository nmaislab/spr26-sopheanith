"""Timing and weights report for TOPSIS runs (needs topsis-scheduler-weights-2.1).

    python trace_report.py                      # every topsis result folder
    python trace_report.py --batch weights_demo # only one folder
    python trace_report.py --timeline 3         # also print the full timeline of 3 jobs per run

For every TOPSIS run it shows:
  1. which weights were used and where each job went (with the node ranking)
  2. the scheduling delay split into parts (median and p95, in ms):
       queue wait     job submitted -> scheduler first sees it
       in-cycle wait  seen -> its decision starts (behind other jobs, or retries when full)
       state read     reading pods, nodes and weights (shared by the whole cycle)
       decision       room check (filter) + TOPSIS math
       bind           until Kubernetes accepts the binding
       end-to-end     submitted -> bound
Saves results/comparison/timing_report.csv. Result files are only read.
"""
import argparse
import csv
import json
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE / "results" / "topsis"
SKIP = {"scheduler_logs", "combined", "comparison"}
PARTS = [("queue_wait_ms", "queue wait"), ("queue_wait_from_created_ms", "queue (K8s 1s)"), ("in_cycle_wait_ms", "in-cycle wait"), ("state_read_ms", "state read"),
         ("filter_ms", "filter"), ("topsis_math_ms", "TOPSIS math"), ("decision_ms", "decision"),
         ("bind_ms", "bind"), ("event_ms", "event"), ("annotate_ms", "annotate"), ("end_to_end_ms", "end-to-end")]


def parse_ranking(raw_log):
    out = {}
    for line in raw_log.splitlines():
        i = line.find("RANKING pod=")
        if i < 0:
            continue
        f = dict(p.split("=", 1) for p in line[i + len("RANKING "):].split() if "=" in p)
        out[f.get("pod")] = {"weights": f.get("weights"), "weights_source": f.get("source"),
                             "weights_version": f.get("version"), "ranking": f.get("ranking")}
    return out


def med_p95(vals):
    vals = sorted(v for v in vals if v is not None)
    if not vals:
        return None, None
    p95 = vals[min(len(vals) - 1, int(round(0.95 * (len(vals) - 1))))]
    return statistics.median(vals), p95


def fmt(v):
    if v is None:
        return "-"
    return f"{v:.3f}" if v < 10 else f"{v:.1f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", help="only this folder inside results/topsis")
    ap.add_argument("--timeline", type=int, default=0, help="print the full timeline of N jobs per run")
    args = ap.parse_args()

    folders = [ROOT] + sorted(p for p in ROOT.iterdir() if p.is_dir() and p.name not in SKIP) if ROOT.exists() else []
    if args.batch:
        folders = [ROOT / args.batch]
    rows = []
    for folder in folders:
        files = sorted(list(folder.glob("exp*.json")) + list(folder.glob("test*.json")))
        if not files:
            continue
        print(f"\n=== {folder.name if folder != ROOT else 'unsorted'} ===")
        for f in files:
            data = json.loads(f.read_text())
            jobs = data.get("jobs", [])
            # fill weights/ranking from the saved scheduler log (RANKING lines) if missing
            log_file = folder / "scheduler_logs" / f"{f.stem}.log"
            if log_file.exists() and not any(j.get("ranking") for j in jobs):
                rk = parse_ranking(log_file.read_text(encoding="utf-8", errors="replace"))
                used = {}
                for j in jobs:
                    r = rk.get(j.get("pod_name"))
                    if r:
                        j.update(r)
                        k = f"{r['weights']} ({r['weights_source']}, {r['weights_version']})"
                        used[k] = used.get(k, 0) + 1
                if used:
                    data.setdefault("summary", {})["weights_used"] = used
            s = data.get("summary", {})
            exp = data.get("experiment", {})
            print(f"\n{f.stem}  (clock offset {exp.get('clock_offset_ms')} ms +/- {exp.get('clock_uncertainty_ms')})")
            print(f"  nodes: {s.get('node_distribution')}")
            print(f"  weights: {s.get('weights_used') or 'not recorded (old scheduler version?)'}")
            rankings = {}
            for j in jobs:
                if j.get("ranking"):
                    rankings[j["ranking"].split(";")[0].split("=")[0]] = j["ranking"]
            for top, rk in list(rankings.items())[:3]:
                print(f"  example ranking (best first): {rk.replace(';', '  ')}")
            if not any(j.get("decision_ms") is not None for j in jobs):
                print("  no TIMING data in this file")
                continue
            print(f"  {'part':<15}{'median ms':>12}{'p95 ms':>12}")
            row = {"batch": folder.name, "file": f.stem, "jobs": len(jobs),
                   "nodes": s.get("node_distribution"), "weights": "; ".join(s.get("weights_used", {}))}
            for key, label in PARTS:
                m, p = med_p95(j.get(key) for j in jobs)
                print(f"  {label:<15}{fmt(m):>12}{fmt(p):>12}")
                row[f"{label} median ms"] = m
                row[f"{label} p95 ms"] = p
            rows.append(row)
            for j in jobs[:args.timeline]:
                t0 = j.get("t_submitted_ms")
                print(f"  timeline {j['pod_name']} -> {j.get('node')} (attempts {j.get('attempts')})")
                for label, key in [("submitted", "t_submitted_ms"), ("first seen", "t_first_seen_ms"),
                                   ("decision start", "t_decision_start_ms"), ("bound", "t_bound_ms")]:
                    v = j.get(key)
                    rel = f"+{v - t0:.1f} ms" if v is not None and t0 is not None else ""
                    print(f"      {label:<15}{rel}")
                print(f"      (filter {fmt(j.get('filter_ms'))} ms, TOPSIS {fmt(j.get('topsis_math_ms'))} ms, "
                      f"bind {fmt(j.get('bind_ms'))} ms; Kubernetes: scheduled {j.get('scheduled')}, "
                      f"started {j.get('container_started')}, finished {j.get('container_finished')})")
    if rows:
        out = HERE / "results" / "comparison" / "timing_report.csv"
        out.parent.mkdir(parents=True, exist_ok=True)
        keys = list(dict.fromkeys(k for r in rows for k in r))
        with out.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)
        print(f"\nSaved {out}")
    else:
        print("No TOPSIS result files found.")


if __name__ == "__main__":
    main()
