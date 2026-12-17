"""Runs many experiments in a row, so it can go overnight.

Examples:
    # Small first check: L1 at 10 jobs, both schedulers, 1 run
    python run_all.py --mode unified --levels L1 --counts 10 --runs 1

    # Save straight into a named folder (NOV24)
    python run_all.py --mode unified --levels L1 --counts 10 --runs 3 --schedulers topsis --batch weights_cpu

    # Full unified sweep, 3 runs each
    python run_all.py --mode unified --levels L1 L2 L3 --counts 10 20 40 80 160 320 --runs 3

    # Hybrid sweep
    python run_all.py --mode hybrid --counts 10 20 40 80 160 320 --runs 3

If it stops halfway (laptop sleeps, error), just run the same command again.
Finished experiments are skipped because their result files already exist.

Fairness: on odd runs TOPSIS goes first, on even runs default goes first, so
neither scheduler always gets the "fresh" cluster.
"""
import argparse
import time
import traceback
from types import SimpleNamespace

import experiments as cfg
import run_experiment as rx


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["unified", "hybrid", "conflict"], required=True)
    p.add_argument("--levels", nargs="+", default=list(cfg.LEVELS))
    p.add_argument("--counts", nargs="+", type=int, default=cfg.JOB_COUNTS)
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--timeout", type=int, default=3600)
    p.add_argument("--cooldown", type=int, default=20)
    p.add_argument("--schedulers", nargs="+", choices=cfg.ALL_SCHEDULERS, default=cfg.SCHEDULERS,
                   help="which schedulers to run (default: topsis default)")
    p.add_argument("--batch", help="save into results/<scheduler>/<batch>/ (folder name), NOV24")
    args = p.parse_args()

    levels = args.levels if args.mode == "unified" else [None]
    plan = []
    for lv in levels:
        for n in args.counts:
            for r in range(1, args.runs + 1):
                # rotate the starting scheduler each run so none always goes first
                k = (r - 1) % len(args.schedulers)
                order = args.schedulers[k:] + args.schedulers[:k]
                for s in order:
                    plan.append((lv, n, r, s))

    rx.log(f"Planned {len(plan)} experiment runs")
    failures = []
    start = time.time()
    for i, (lv, n, r, s) in enumerate(plan, 1):
        rx.log(f"##### {i}/{len(plan)} #####")
        one = SimpleNamespace(mode=args.mode, level=lv, jobs=n, scheduler=s, run=r, seed=None,
                              timeout=args.timeout, sample_every=15, cooldown=args.cooldown,
                              overwrite=False, keep=False, batch=args.batch)
        try:
            rx.run(one)
        except Exception:
            traceback.print_exc()
            failures.append((lv, n, r, s))
            rx.cleanup()
    rx.log(f"All done in {(time.time() - start) / 60:.1f} min. Failed runs: {failures or 'none'}")


if __name__ == "__main__":
    main()
