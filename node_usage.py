"""Node utilization summary for the report.

    python node_usage.py

Reads every result file in results/<scheduler>/<batch>/ and uses the
kubectl top samples that were saved every 15 s during each run.

For each batch, experiment and scheduler it prints (average of all runs):
  - average and peak CPU used on each node, in cores
  - average and peak memory used on each node, in Mi
  - CPU and memory used by the scheduler pod itself

CPU is shown in cores, not %, because kubectl top % is based on the 12 CPUs
Kubernetes thinks each node has. Each node really has 2 CPUs.

Also saves everything to results/comparison/node_usage.csv
Your result files are only read, never changed.
"""
import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
SCHEDULERS = ("topsis", "default", "simple")
SKIP_DIRS = {"scheduler_logs", "combined", "comparison"}
NODES = ("minikube", "minikube-m02", "minikube-m03")
SHORT = {"minikube": "minikube", "minikube-m02": "m02", "minikube-m03": "m03"}


def result_files(folder):
    return sorted(list(folder.glob("exp*.json")) + list(folder.glob("test*.json")))


def experiment_label(path):
    # exp13_L3_unified_20jobs_run2.json -> L3, 20 jobs
    parts = path.stem.split("_")
    level = parts[1]
    jobs = next((p for p in parts if p.endswith("jobs")), "?jobs")
    return f"{level}, {jobs[:-4]} jobs"


def one_run(data):
    """Average and peak per node for one run, from the raw samples."""
    per_node = defaultdict(lambda: {"cpu": [], "mem": []})
    sched_cpu, sched_mem = [], []
    for s in data.get("usage_samples", []):
        for node, v in s.get("nodes", {}).items():
            per_node[node]["cpu"].append(v["cpu_m"] / 1000)
            per_node[node]["mem"].append(v["mem_mi"])
        for pod, v in s.get("scheduler_pods", {}).items():
            sched_cpu.append(v["cpu_m"])
            sched_mem.append(v["mem_mi"])
    out = {}
    for node, v in per_node.items():
        if v["cpu"]:
            out[node] = {"cpu_avg": statistics.fmean(v["cpu"]), "cpu_max": max(v["cpu"]),
                         "mem_avg": statistics.fmean(v["mem"]), "mem_max": max(v["mem"])}
    sched = None
    if sched_cpu:
        sched = {"cpu_avg": statistics.fmean(sched_cpu), "cpu_max": max(sched_cpu),
                 "mem_avg": statistics.fmean(sched_mem)}
    return out, sched, len(data.get("usage_samples", []))


def main():
    # rows[(batch, experiment, scheduler)] = list of per-run results
    rows = defaultdict(list)
    for sched in SCHEDULERS:
        root = RESULTS / sched
        if not root.exists():
            continue
        folders = [root] + sorted(p for p in root.iterdir() if p.is_dir() and p.name not in SKIP_DIRS)
        for folder in folders:
            batch = "unsorted" if folder == root else folder.name
            for f in result_files(folder):
                data = json.loads(f.read_text())
                rows[(batch, experiment_label(f), sched)].append(one_run(data))

    if not rows:
        print("No result files found in results/topsis or results/default.")
        return

    csv_rows = []
    current_batch = None
    for (batch, exp, sched) in sorted(rows, key=lambda k: (k[0], k[1], k[2])):
        runs = rows[(batch, exp, sched)]
        if batch != current_batch:
            current_batch = batch
            print(f"\n=== {batch} ===")
            print(f"{'Experiment':<14}{'Scheduler':<10}"
                  + "".join(f"{SHORT[n] + ' CPU avg/peak':>24}" for n in NODES)
                  + "".join(f"{SHORT[n] + ' Mem avg':>18}" for n in NODES)
                  + f"{'Sched CPU':>12}{'Sched Mem':>12}{'Samples':>9}")

        node_vals = {}
        for n in NODES:
            got = [r[0][n] for r in runs if n in r[0]]
            if got:
                node_vals[n] = {k: statistics.fmean(g[k] for g in got)
                                for k in ("cpu_avg", "cpu_max", "mem_avg", "mem_max")}
        scheds = [r[1] for r in runs if r[1]]
        sched_cpu = statistics.fmean(s["cpu_avg"] for s in scheds) if scheds else None
        sched_mem = statistics.fmean(s["mem_avg"] for s in scheds) if scheds else None
        samples = sum(r[2] for r in runs)

        line = f"{exp:<14}{sched:<10}"
        for n in NODES:
            v = node_vals.get(n)
            text = "%.2f / %.2f cores" % (v["cpu_avg"], v["cpu_max"]) if v else "no data"
            line += text.rjust(24)
        for n in NODES:
            v = node_vals.get(n)
            text = "%.0f Mi" % v["mem_avg"] if v else "-"
            line += text.rjust(18)
        line += ("%.0fm" % sched_cpu if sched_cpu is not None else "-").rjust(12)
        line += ("%.0f Mi" % sched_mem if sched_mem is not None else "-").rjust(12)
        line += f"{samples:>9}"
        print(line)

        row = {"Batch": batch, "Experiment": exp, "Scheduler": sched, "Runs": len(runs),
               "Samples": samples}
        for n in NODES:
            v = node_vals.get(n, {})
            row[f"{SHORT[n]} CPU avg (cores)"] = round(v["cpu_avg"], 3) if v else ""
            row[f"{SHORT[n]} CPU peak (cores)"] = round(v["cpu_max"], 3) if v else ""
            row[f"{SHORT[n]} Mem avg (Mi)"] = round(v["mem_avg"]) if v else ""
            row[f"{SHORT[n]} Mem peak (Mi)"] = round(v["mem_max"]) if v else ""
        row["Scheduler pod CPU avg (m)"] = round(sched_cpu, 1) if sched_cpu is not None else ""
        row["Scheduler pod Mem avg (Mi)"] = round(sched_mem, 1) if sched_mem is not None else ""
        csv_rows.append(row)

    out_dir = RESULTS / "comparison"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "node_usage.csv"
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(csv_rows[0]))
        w.writeheader()
        w.writerows(csv_rows)
    print(f"\nSaved {out}")
    print("Note: 'no data' means the run finished before the first 15 s sample (common for L1).")


if __name__ == "__main__":
    main()
