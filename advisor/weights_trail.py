"""Evidence that the scheduler really uses the advisor's weights.

    python advisor\\weights_trail.py                      # newest advisor log
    python advisor\\weights_trail.py --advisor-log results\\advisor\\rule_xxx.jsonl

For every weights version the advisor wrote, it shows:
  - when the advisor wrote it, the weights, and why (the monitoring data)
  - when the scheduler started using it (its "WEIGHTS in use ... version=" line)
    and the delay between the two
  - how many pods the scheduler placed with that version, and on which nodes
    (its "RANKING ... version=" lines)
Reads the live scheduler log with kubectl, or a saved one with --scheduler-log.
Saves results/advisor/weights_trail.csv.
"""
import argparse
import csv
import json
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ADV_DIR = HERE.parent / "results" / "advisor"


def fields(line, marker):
    i = line.find(marker)
    return dict(p.split("=", 1) for p in line[i + len(marker):].split() if "=" in p)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--advisor-log")
    ap.add_argument("--scheduler-log", help="saved log file; default: kubectl logs of the running scheduler")
    args = ap.parse_args()

    adv = Path(args.advisor_log) if args.advisor_log else max(ADV_DIR.glob("*.jsonl"), key=lambda p: p.stat().st_mtime)
    writes = []
    for line in adv.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r.get("written"):
            writes.append(r)
    if args.scheduler_log:
        sched = Path(args.scheduler_log).read_text(encoding="utf-8", errors="replace")
    else:
        sched = subprocess.run(["kubectl", "-n", "kube-system", "logs", "deploy/topsis-scheduler"],
                               capture_output=True, text=True).stdout

    picked = {}  # version -> first time the scheduler used it (epoch ms)
    pods = defaultdict(Counter)  # version -> node -> count
    for line in sched.splitlines():
        if "WEIGHTS in use:" in line:
            f = fields(line, "WEIGHTS in use:")
            v = f.get("version")
            if v and v not in picked and f.get("at", "").isdigit():
                picked[v] = int(f["at"])
        elif "RANKING pod=" in line:
            f = fields(line, "RANKING ")
            pods[f.get("version")][f.get("selected")] += 1

    print(f"advisor log: {adv.name}  ({len(writes)} weight updates)")
    print(f"{'version':<26}{'weights (exec,energy,cpu,mem,bal)':<38}{'used after':>11}  pods placed       reason")
    rows = []
    for r in writes:
        v = r["version"]
        written_ms = r["snapshot"]["epoch_ms"]
        lag = f"{(picked[v] - written_ms) / 1000:.1f} s" if v in picked else "not yet"
        placed = dict(pods.get(v, {}))
        w = ",".join(f"{x:.3f}" for x in r["new"])
        print(f"{v:<26}{w:<38}{lag:>11}  {str(placed or '-'):<17} {r['reason']}")
        rows.append({"version": v, "written_epoch_ms": written_ms, "weights": w,
                     "scheduler_used_epoch_ms": picked.get(v), "lag_s": (picked[v] - written_ms) / 1000 if v in picked else None,
                     "pods_placed": sum(placed.values()), "nodes": json.dumps(placed), "reason": r["reason"],
                     "cpu_pressure": r["signals"]["cpu_pressure"], "mem_pressure": r["signals"]["mem_pressure"],
                     "imbalance": r["signals"]["imbalance"]})
    other = {v: dict(c) for v, c in pods.items() if v not in {r["version"] for r in writes}}
    if other:
        print(f"pods placed with other versions (not from this advisor log): {other}")
    if rows:
        out = ADV_DIR / "weights_trail.csv"
        with out.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print(f"Saved {out}")
    print("Note: 'used after' includes up to 10 s while the scheduler is idle (it checks the weights every 10 s"
          " when no pods wait, and every 1 s cycle when pods wait).")


if __name__ == "__main__":
    main()
