"""Combines results batch by batch (one batch = one folder you made).

    python combine_results.py

Reads:
    results/topsis/<batch>/exp*.json
    results/default/<batch>/exp*.json
  (files sitting directly in results/topsis or results/default are treated as
   a batch called "unsorted")

Writes, for every batch:
    results/topsis/<batch>/combined/<batch>_combined.xlsx  + .csv   (all TOPSIS jobs in that batch)
    results/default/<batch>/combined/<batch>_combined.xlsx + .csv   (same name, default jobs)
    results/comparison/<batch>_comparison.xlsx    + .csv   (TOPSIS vs default)

Excel colors: green = passed / better, red = failed / worse.
Your original experiment files are only read, never changed.

Excel needs:  pip install openpyxl   (CSV files are written either way)
"""
import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path

try:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    HAVE_EXCEL = True
except ImportError:
    HAVE_EXCEL = False

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
SCHEDULERS = ("topsis", "default", "simple")
SKIP_DIRS = {"scheduler_logs", "combined", "comparison"}

GREEN = "C6EFCE"
RED = "FFC7CE"
GREY = "F2F2F2"
HEADER = "305496"


# ------------------------------------------------------------------ loading

def find_batches():
    """{batch_name: {scheduler: [result dicts]}}"""
    batches = defaultdict(lambda: defaultdict(list))
    for sched in SCHEDULERS:
        root = RESULTS / sched
        if not root.exists():
            continue
        for f in result_files(root):
            batches["unsorted"][sched].append(load(f))
        for d in sorted(p for p in root.iterdir() if p.is_dir() and p.name not in SKIP_DIRS):
            for f in result_files(d):
                batches[d.name][sched].append(load(f))
    return {b: v for b, v in batches.items() if any(v.values())}


def result_files(folder):
    """Main experiment files (exp...) and troubleshooting files (test...)."""
    return sorted(list(folder.glob("exp*.json")) + list(folder.glob("test*.json")))


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def base_name(result):
    return result["experiment"]["name"].rsplit("_run", 1)[0]


def exp_sort_key(result):
    e = result["experiment"]
    return (e["experiment_number"] or 0, e["jobs"], e["run"])


def passed(job):
    return job.get("phase") == "Succeeded" and job.get("workload_status") == "succeeded"


def mean_std(values):
    vals = [v for v in values if v is not None]
    if not vals:
        return None, None
    return statistics.fmean(vals), (statistics.stdev(vals) if len(vals) > 1 else 0.0)


def rnd(v, n=3):
    return round(v, n) if isinstance(v, float) else v


# ------------------------------------------------------------------ table builders

JOB_COLUMNS = [
    ("Experiment", lambda r, j: base_name(r)),
    ("Run", lambda r, j: r["experiment"]["run"]),
    ("Job #", lambda r, j: int(j["job_index"]) if j.get("job_index") else None),
    ("Level", lambda r, j: j.get("level")),
    ("Status", lambda r, j: "Passed" if passed(j) else "Failed"),
    ("Fail reason", lambda r, j: j.get("fail_reason")),
    ("Node", lambda r, j: j.get("node")),
    ("Scheduling latency (s)", lambda r, j: j.get("scheduling_latency_s")),
    ("Waiting time (s)", lambda r, j: j.get("waiting_time_s")),
    ("Completion time (s)", lambda r, j: j.get("completion_time_s")),
    ("Execution time (s)", lambda r, j: j.get("execution_time_s")),
    ("CPU time (s)", lambda r, j: j.get("cpu_time_s")),
    ("CPU used (cores)", lambda r, j: j.get("cpu_utilization_cores")),
    ("Peak memory (MB)", lambda r, j: j.get("peak_memory_mb")),
    # Written by the TOPSIS scheduler itself (empty for default and the old image)
    ("TOPSIS calc (ms)", lambda r, j: j.get("topsis_calc_ms")),
    ("TOPSIS binding (ms)", lambda r, j: j.get("topsis_binding_ms")),
    ("TOPSIS total (ms)", lambda r, j: j.get("topsis_total_ms")),
    ("Created", lambda r, j: j.get("created")),
    ("Scheduled", lambda r, j: j.get("scheduled")),
    ("Started", lambda r, j: j.get("container_started")),
    ("Finished", lambda r, j: j.get("container_finished")),
    ("Pod name", lambda r, j: j.get("pod_name")),
]


def job_rows(results):
    rows = []
    for r in sorted(results, key=exp_sort_key):
        for j in sorted(r["jobs"], key=lambda j: int(j["job_index"]) if j.get("job_index") else 9999):
            rows.append([fn(r, j) for _, fn in JOB_COLUMNS])
    return [name for name, _ in JOB_COLUMNS], rows


def scheduler_peak(result, which):
    usage = result.get("usage_summary", {}).get(which, {})
    prefix = "topsis-scheduler" if result["experiment"]["scheduler"] == "topsis" else "kube-scheduler"
    vals = [v["max"] for k, v in usage.items() if k.startswith(prefix)]
    return max(vals) if vals else None


def run_summary(result):
    e, s = result["experiment"], result["summary"]
    m = lambda k: (s.get(k) or {}).get("mean")
    return {
        "Experiment": base_name(result),
        "Mode": e["mode"],
        "Level": e["level"],
        "Jobs": e["jobs"],
        "Run": e["run"],
        "Level mix": ", ".join(f"{k}={v}" for k, v in e.get("level_mix", {}).items()),
        "Succeeded": s["jobs_succeeded"],
        "Failed": e["jobs"] - s["jobs_succeeded"],
        "Result": f"{s['jobs_succeeded']}/{e['jobs']}",
        "Failure rate (%)": rnd((s.get("failure_rate") or 0) * 100, 1),
        "Throughput (jobs/min)": s.get("throughput_jobs_per_min"),
        "Makespan (s)": s.get("makespan_s"),
        "Avg scheduling latency (s)": m("scheduling_latency_s"),
        "Avg waiting time (s)": m("waiting_time_s"),
        "Avg completion time (s)": m("completion_time_s"),
        "Avg execution time (s)": m("execution_time_s"),
        "Avg CPU time (s)": m("cpu_time_s"),
        "Avg peak memory (MB)": m("peak_memory_mb"),
        "Nodes used": "; ".join(f"{n}={c}" for n, c in sorted(s.get("node_distribution", {}).items())),
        "Fail reasons": "; ".join(f"{k}={v}" for k, v in (s.get("fail_reasons") or {}).items()),
        "Avg TOPSIS calc (ms)": m("topsis_calc_ms"),
        "Avg TOPSIS total (ms)": m("topsis_total_ms"),
        "Scheduler CPU max (m)": scheduler_peak(result, "scheduler_cpu_m"),
        "Scheduler memory max (Mi)": scheduler_peak(result, "scheduler_mem_mi"),
    }


# (label, key in run_summary, higher_is_better)
COMPARE_METRICS = [
    ("Jobs succeeded", "Succeeded", True),
    ("Failure rate (%)", "Failure rate (%)", False),
    ("Throughput (jobs/min)", "Throughput (jobs/min)", True),
    ("Makespan (s)", "Makespan (s)", False),
    ("Scheduling latency (s)", "Avg scheduling latency (s)", False),
    ("Waiting time (s)", "Avg waiting time (s)", False),
    ("Completion time (s)", "Avg completion time (s)", False),
    ("Execution time (s)", "Avg execution time (s)", False),
    ("CPU time (s)", "Avg CPU time (s)", False),
    ("Peak memory (MB)", "Avg peak memory (MB)", False),
    ("Scheduler CPU max (m)", "Scheduler CPU max (m)", False),
    ("Scheduler memory max (Mi)", "Scheduler memory max (Mi)", False),
]


def comparison_tables(batch, topsis_results, default_results):
    t_runs = defaultdict(list)
    d_runs = defaultdict(list)
    for r in topsis_results:
        t_runs[base_name(r)].append(run_summary(r))
    for r in default_results:
        d_runs[base_name(r)].append(run_summary(r))
    exps = sorted(set(t_runs) | set(d_runs),
                  key=lambda n: int(n[3:5]) if n[3:5].isdigit() else 999)

    warnings = []
    success_rows, metric_rows = [], []
    for exp in exps:
        t, d = t_runs.get(exp, []), d_runs.get(exp, [])
        if len(t) != len(d):
            warnings.append(f"{batch}/{exp}: TOPSIS has {len(t)} runs, default has {len(d)}")
        jobs = (t or d)[0]["Jobs"]

        ts_mean, _ = mean_std(x["Succeeded"] for x in t)
        ds_mean, _ = mean_std(x["Succeeded"] for x in d)
        tt, _ = mean_std(x["Throughput (jobs/min)"] for x in t)
        dt, _ = mean_std(x["Throughput (jobs/min)"] for x in d)
        success_rows.append({
            "Experiment": exp, "Jobs": jobs,
            "TOPSIS runs": len(t), "Default runs": len(d),
            "TOPSIS succeeded (avg)": f"{round(ts_mean)}/{jobs}" if ts_mean is not None else None,
            "TOPSIS failed (%)": rnd((1 - ts_mean / jobs) * 100, 1) if ts_mean is not None else None,
            "Default succeeded (avg)": f"{round(ds_mean)}/{jobs}" if ds_mean is not None else None,
            "Default failed (%)": rnd((1 - ds_mean / jobs) * 100, 1) if ds_mean is not None else None,
            "TOPSIS throughput": rnd(tt, 1), "Default throughput": rnd(dt, 1),
            "TOPSIS vs default throughput (%)": rnd((tt - dt) / dt * 100, 1) if tt and dt else None,
        })

        for label, key, higher_better in COMPARE_METRICS:
            tm, tsd = mean_std(x[key] for x in t)
            dm, dsd = mean_std(x[key] for x in d)
            diff = pct = better = None
            if tm is not None and dm is not None:
                diff = tm - dm
                pct = diff / dm * 100 if dm else None
                if abs(diff) > 1e-9:
                    topsis_wins = diff > 0 if higher_better else diff < 0
                    better = "TOPSIS" if topsis_wins else "Default"
                else:
                    better = "Same"
            metric_rows.append({
                "Experiment": exp, "Metric": label,
                "TOPSIS avg": rnd(tm), "TOPSIS std": rnd(tsd),
                "Default avg": rnd(dm), "Default std": rnd(dsd),
                "Difference": rnd(diff), "Difference (%)": rnd(pct, 1) if pct is not None else None,
                "Better": better,
            })

    node_rows = []
    for exp in exps:
        for sched, runs in (("TOPSIS", t_runs.get(exp, [])), ("Default", d_runs.get(exp, []))):
            for x in sorted(runs, key=lambda x: x["Run"]):
                node_rows.append({"Experiment": exp, "Scheduler": sched, "Run": x["Run"],
                                  "Result": x["Result"], "Nodes used": x["Nodes used"]})
    return success_rows, metric_rows, node_rows, warnings


# ------------------------------------------------------------------ writers

def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def dict_table(dicts):
    header = list(dicts[0]) if dicts else []
    return header, [[d.get(h) for h in header] for d in dicts]


def add_sheet(wb, title, header, rows, row_color=None, cell_color=None):
    ws = wb.create_sheet(title)
    ws.append(header)
    for row in rows:
        ws.append(row)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=HEADER)
        c.alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[1].height = 32
    ws.freeze_panes = "A2"
    if rows:
        ws.auto_filter.ref = ws.dimensions
    for i, row in enumerate(rows, start=2):
        color = row_color(row) if row_color else None
        if color:
            for c in ws[i]:
                c.fill = PatternFill("solid", fgColor=color)
        if cell_color:
            for col, color in cell_color(row).items():
                ws.cell(row=i, column=col + 1).fill = PatternFill("solid", fgColor=color)
    for idx, name in enumerate(header, start=1):
        longest = max([len(str(name))] + [len(str(r[idx - 1])) for r in rows if r[idx - 1] is not None])
        ws.column_dimensions[get_column_letter(idx)].width = min(max(10, longest + 2), 40)
    return ws


def write_scheduler_files(batch, sched, results):
    batch_dir = RESULTS / sched / batch if batch != "unsorted" else RESULTS / sched
    out_dir = batch_dir / "combined"
    out_dir.mkdir(parents=True, exist_ok=True)
    name = f"{batch}_combined"
    header, rows = job_rows(results)
    write_csv(out_dir / f"{name}.csv", header, rows)
    if not HAVE_EXCEL:
        return out_dir / f"{name}.csv"

    wb = Workbook()
    wb.remove(wb.active)
    run_dicts = [run_summary(r) for r in sorted(results, key=exp_sort_key)]
    rh, rr = dict_table(run_dicts)
    fail_col = rh.index("Failed")
    add_sheet(wb, "Runs", rh, rr, row_color=lambda row: RED if row[fail_col] else GREEN)
    status_col = header.index("Status")
    add_sheet(wb, "Jobs", header, rows, row_color=lambda row: GREEN if row[status_col] == "Passed" else RED)
    wb.save(out_dir / f"{name}.xlsx")
    return out_dir / f"{name}.xlsx"


def write_comparison_files(batch, success_rows, metric_rows, node_rows):
    out_dir = RESULTS / "comparison"
    out_dir.mkdir(parents=True, exist_ok=True)
    name = f"{batch}_comparison"
    mh, mr = dict_table(metric_rows)
    write_csv(out_dir / f"{name}.csv", mh, mr)
    if not HAVE_EXCEL:
        return out_dir / f"{name}.csv"

    wb = Workbook()
    wb.remove(wb.active)

    sh, sr = dict_table(success_rows)
    tf, df = sh.index("TOPSIS failed (%)"), sh.index("Default failed (%)")

    def success_colors(row):
        colors = {}
        for col in (tf, df):
            if row[col] is not None:
                colors[col] = GREEN if row[col] == 0 else RED
                colors[col - 1] = colors[col]
        return colors
    add_sheet(wb, "Success", sh, sr, cell_color=success_colors)

    better_col = mh.index("Better")

    def better_colors(row):
        if row[better_col] == "TOPSIS":
            return {better_col: GREEN, 2: GREEN, 4: RED}
        if row[better_col] == "Default":
            return {better_col: RED, 2: RED, 4: GREEN}
        return {}
    exp_col = 0
    shade = {}
    for row in mr:
        shade.setdefault(row[exp_col], GREY if len(shade) % 2 else None)
    add_sheet(wb, "Comparison", mh, mr,
              row_color=lambda row: shade.get(row[exp_col]),
              cell_color=better_colors)

    nh, nr = dict_table(node_rows)
    add_sheet(wb, "Nodes", nh, nr,
              row_color=lambda row: GREEN if row[3].split("/")[0] == row[3].split("/")[1] else RED)
    wb.save(out_dir / f"{name}.xlsx")
    return out_dir / f"{name}.xlsx"


# ------------------------------------------------------------------ main

def main():
    batches = find_batches()
    if not batches:
        print("No result files found under results/topsis or results/default.")
        return
    if not HAVE_EXCEL:
        print("openpyxl is not installed, so only CSV files will be written.")
        print("For colored Excel files run:  pip install openpyxl\n")

    all_warnings = []
    for batch, by_sched in batches.items():
        t, d = by_sched.get("topsis", []), by_sched.get("default", [])
        counts = ", ".join(f"{len(v)} {k} runs" for k, v in by_sched.items() if v)
        print(f"== {batch}: {counts}")
        for sched, results in by_sched.items():
            if results:
                path = write_scheduler_files(batch, sched, results)
                print(f"   wrote {path.relative_to(HERE)}")
        if t and d:
            success, metrics, nodes, warnings = comparison_tables(batch, t, d)
            path = write_comparison_files(batch, success, metrics, nodes)
            print(f"   wrote {path.relative_to(HERE)}")
            all_warnings += warnings
        else:
            all_warnings.append(f"{batch}: only found results for one scheduler, no comparison made")

    if all_warnings:
        print("\nHeads up:")
        for w in all_warnings:
            print("  - " + w)


if __name__ == "__main__":
    main()
