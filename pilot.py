"""DEC1 pilot: controlled comparison of K0, K1, K2 and K3 on the same jobs.

    K0 = default Kubernetes scheduler   (advisor only watches, --dry-run)
    K1 = TOPSIS, fixed 0.2 weights      (advisor --mode fixed)
    K2 = TOPSIS, rule based weights     (advisor --mode rule)
    K3 = TOPSIS, LLM weights            (advisor --mode llm)

A scenario is a WORKLOAD under a resource CONDITION:
    workloads:  L1 (simple), L2 (moderate), L3 (advanced),
                conflict (half CPU heavy LC jobs, half memory heavy LM jobs)
    conditions: relaxed     (no background load)
                moderate    (load\\conditions\\moderate.yaml, about half full,
                             m02 short on CPU, m03 short on memory)
                competitive (load\\conditions\\competitive.yaml, tight, so L3
                             and conflict jobs must wait for room)

Run from the Nov24 folder, in ONE PowerShell window (pilot.py starts and
stops the advisor by itself, so no second window is needed):

    # see the plan and a time estimate, run nothing
    python pilot.py --tag dec1 --conditions relaxed moderate competitive --workloads L1 L2 L3 --jobs 20 --runs 1 --plan-only

    # stage A: every scenario once, 20 jobs (about 2 to 3 hours)
    python pilot.py --tag dec1A --conditions relaxed moderate competitive --workloads L1 L2 L3 conflict --jobs 20 --runs 1

    # stage B: the hard scenarios, 40 jobs, 3 runs (overnight)
    python pilot.py --tag dec1B --conditions moderate competitive --workloads L3 conflict --jobs 40 --runs 3

    # then the report
    python pilot_report.py --tag dec1B

K3 uses a local Ollama model by default (gemma2:2b fits next to Minikube).
For a cloud model add, for example:
    --provider openai --model <deployment> --api-url https://<resource>.openai.azure.com/openai/v1/chat/completions
(the key goes in the REASONPOD_LLM_KEY environment variable).

Fairness, every run:
  - same jobs, same order, same seed for every arm
  - the ConfigMap is reset to 0.2 each before every arm
  - same idle time before every arm (--warmup, so K2 and K3 can settle)
  - the arm that goes first changes every run (K0 K1 K2 K3, then K1 K2 K3 K0, ...)
  - K0 also runs the advisor in watch only mode, so every arm has the same
    monitoring load and the same utilization log
If it stops halfway, run the same command again: finished runs are skipped.
Everything goes to results/pilot/<tag>/ (manifest.jsonl, advisor logs) and to
results/<default|topsis>/pilot_<tag>/<condition>_<workload>/<arm>/ (job results).
"""
import argparse
import json
import subprocess
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import experiments as cfg
import run_experiment as rx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "advisor"))
import reasonpod_advisor as adv  # noqa: E402

ARMS = {
    "K0": {"scheduler": "default", "advisor": ["--mode", "fixed", "--dry-run"]},
    "K1": {"scheduler": "topsis", "advisor": ["--mode", "fixed"]},
    "K2": {"scheduler": "topsis", "advisor": ["--mode", "rule"]},
    "K3": {"scheduler": "topsis", "advisor": ["--mode", "llm"]},
}
CONDITIONS = ["relaxed", "moderate", "competitive"]
WORKLOADS = ["L1", "L2", "L3", "conflict", "hybrid", "shift"]  # DEC7: shift = E4
# rough minutes per run from the Nov 17 and Nov 21 runs (20 jobs), for the estimate only
EST_MIN = {"L1": 0.2, "L2": 0.6, "L3": 2.5, "conflict": 1.0, "hybrid": 1.5, "shift": 4.0}
LOAD_NS = "reasonpod-load"


def workload_mode(w):
    if w in cfg.LEVELS:
        return "unified", w
    return w, None  # conflict / hybrid


def batch_name(tag, condition, workload, arm):
    return f"pilot_{tag}/{condition}_{workload}/{arm}"


def result_path(tag, condition, workload, arm, jobs, run):
    mode, level = workload_mode(workload)
    name = cfg.result_file_name(mode, level, jobs, run)
    return HERE / "results" / ARMS[arm]["scheduler"] / batch_name(tag, condition, workload, arm) / f"{name}.json"


# ---------------------------------------------------------------- cluster setup
def set_condition(condition):
    """Remove every background reserve pod, then add the ones for this condition."""
    rx.kubectl(["apply", "-f", str(HERE / "load" / "namespace.yaml")])
    rx.kubectl(["delete", "pods", "-n", LOAD_NS, "--all", "--ignore-not-found", "--wait=true",
                "--timeout=180s"], check=False)
    if condition == "relaxed":
        rx.log("Condition relaxed: no background load")
        return
    rx.kubectl(["apply", "-f", str(HERE / "load" / "conditions" / f"{condition}.yaml")])
    out = rx.kubectl(["wait", "--for=condition=Ready", "pod", "-n", LOAD_NS, "-l", f"reasonpod-load={condition}",
                      "--timeout=240s"], check=False)
    rx.log(f"Condition {condition}: {out.strip() or 'applied'}")


def clear_conditions():
    rx.kubectl(["delete", "pods", "-n", LOAD_NS, "--all", "--ignore-not-found", "--wait=false"], check=False)


def reset_weights(tag):
    version = f"pilot-reset-{datetime.now().strftime('%H%M%S')}"
    adv.write_weights(list(adv.BASE), version, f"pilot {tag}: reset to equal before the next arm", "pilot")
    return version


def scheduler_info():
    try:
        d = rx.kubectl_json(["-n", "kube-system", "get", "deploy", "topsis-scheduler"])
        c = d["spec"]["template"]["spec"]["containers"][0]
        return {"image": c.get("image"), "resources": c.get("resources")}
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)[:200]}


# ---------------------------------------------------------------- advisor process
def start_advisor(arm, args, tag_name, out_dir):
    cmd = [sys.executable, str(HERE / "advisor" / "reasonpod_advisor.py"), *ARMS[arm]["advisor"],
           "--interval", str(args.interval), "--tag", tag_name]
    if args.real_cpu:
        cmd += ["--real-cpu", str(args.real_cpu), "--real-mem-mi", str(args.real_mem_mi)]
    if arm == "K3":
        cmd += ["--model", args.model, "--prompt", args.prompt, "--provider", args.provider,
                "--llm-timeout", str(args.llm_timeout), "--fallback", args.fallback]
        if args.no_think:  # DEC7
            cmd += ["--no-think"]
        if args.provider == "ollama":
            cmd += ["--ollama", args.ollama]
        else:
            cmd += ["--api-url", args.api_url, "--api-key-env", args.api_key_env]
    stdout = open(out_dir / f"{tag_name}.out.txt", "w", encoding="utf-8")
    proc = subprocess.Popen(cmd, stdout=stdout, stderr=subprocess.STDOUT, cwd=str(HERE))
    return proc, stdout, cmd


def wait_first_look(proc, log_file, limit):
    """Wait until the advisor has logged at least one look (K3 also loads its model)."""
    t0 = time.time()
    while time.time() - t0 < limit:
        if proc.poll() is not None:
            return False
        if log_file.exists() and any('"snapshot"' in ln for ln in log_file.read_text(encoding="utf-8").splitlines()):
            return True
        time.sleep(1)
    return False


def stop_advisor(proc, stdout):
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
    if stdout:
        stdout.close()


# ---------------------------------------------------------------- plan
def make_plan(args):
    plan = []
    arms = args.arms
    for cond in args.conditions:
        for w in args.workloads:
            for r in range(1, args.runs + 1):
                k = (r - 1) % len(arms)
                for arm in arms[k:] + arms[:k]:
                    plan.append((cond, w, r, arm))
    return plan


def estimate(plan, args):
    per_run_fixed = (args.warmup + 45) / 60  # idle/warm up + cleanup and collecting
    total = 0.0
    for cond, w, r, arm in plan:
        scale = max(1.0, args.jobs / 20)
        slow = {"relaxed": 1.0, "moderate": 1.2, "competitive": 1.8}[cond]
        total += per_run_fixed + EST_MIN[w] * scale * slow
    return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True, help="name of this pilot, e.g. dec1A")
    ap.add_argument("--conditions", nargs="+", choices=CONDITIONS, default=CONDITIONS)
    ap.add_argument("--workloads", nargs="+", choices=WORKLOADS, default=["L1", "L2", "L3"])
    ap.add_argument("--arms", nargs="+", choices=list(ARMS), default=list(ARMS))
    ap.add_argument("--jobs", type=int, default=20)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--shift-after", type=int, default=90, help="DEC7: shift workload, seconds before phase 2")
    ap.add_argument("--warmup", type=int, default=45, help="idle seconds before each arm (K2/K3 settle), same for all")
    ap.add_argument("--timeout", type=int, default=3600)
    ap.add_argument("--interval", type=float, default=15, help="advisor seconds between looks")
    ap.add_argument("--real-cpu", type=float, default=2, help="Minikube: 2. Use 0 on the cloud")
    ap.add_argument("--real-mem-mi", type=float, default=3072, help="Minikube: 3072")
    # K3 options (passed to the advisor)
    ap.add_argument("--model", default="gemma2:2b")
    ap.add_argument("--prompt", choices=["v1", "v2"], default="v2")
    ap.add_argument("--provider", choices=["ollama", "openai"], default="ollama")
    ap.add_argument("--ollama", default="http://localhost:11434")
    ap.add_argument("--no-think", action="store_true", help="DEC7: K3 turns off thinking mode (qwen3)")
    ap.add_argument("--api-url")
    ap.add_argument("--api-key-env", default="REASONPOD_LLM_KEY")
    ap.add_argument("--llm-timeout", type=float, default=30)
    ap.add_argument("--fallback", choices=["keep", "rule"], default="keep")
    ap.add_argument("--plan-only", action="store_true")
    args = ap.parse_args()
    if args.provider == "openai" and not args.api_url:
        sys.exit("--provider openai needs --api-url")

    plan = make_plan(args)
    todo = [p for p in plan if not result_path(args.tag, p[0], p[1], p[3], args.jobs, p[2]).exists()]
    rx.log(f"Pilot {args.tag}: {len(plan)} runs planned, {len(plan) - len(todo)} already done, "
           f"about {estimate(todo, args) / 60:.1f} hours left (rough)")
    for cond, w, r, arm in plan:
        done = result_path(args.tag, cond, w, arm, args.jobs, r).exists()
        rx.log(f"  {cond:<12}{w:<9}run {r}  {arm}{'  (done)' if done else ''}")
    if args.plan_only:
        return

    out_dir = HERE / "results" / "pilot" / args.tag
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = out_dir / "manifest.jsonl"
    with manifest.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"type": "start", "time": datetime.now().isoformat(), "argv": sys.argv[1:],
                             "args": vars(args), "scheduler": scheduler_info(),
                             "nodes": rx.cluster_info()}) + "\n")

    current_cond = None
    failures = []
    t_start = time.time()
    try:
        for i, (cond, w, r, arm) in enumerate(plan, 1):
            res = result_path(args.tag, cond, w, arm, args.jobs, r)
            if res.exists():
                continue
            rx.log(f"########## {i}/{len(plan)}: {cond} {w} run {r} {arm} ##########")
            if cond != current_cond:
                set_condition(cond)
                current_cond = cond
            mode, level = workload_mode(w)
            rec = {"type": "run", "tag": args.tag, "condition": cond, "workload": w, "mode": mode, "level": level,
                   "jobs": args.jobs, "run": r, "arm": arm, "scheduler": ARMS[arm]["scheduler"],
                   "result_json": str(res.relative_to(HERE)), "started": datetime.now().isoformat()}
            proc = stdout = None
            try:
                rec["reset_version"] = reset_weights(args.tag)
                adv_tag = f"pilot_{args.tag}_{cond}_{w}_r{r}_{arm}"
                adv_log = HERE / "results" / "advisor" / f"{adv_tag}.jsonl"
                if adv_log.exists():
                    adv_log.unlink()  # a half run from before; start clean
                proc, stdout, cmd = start_advisor(arm, args, adv_tag, out_dir)
                rec.update({"advisor_log": str(adv_log.relative_to(HERE)), "advisor_cmd": cmd[1:]})
                limit = 360 if arm == "K3" else 90  # K3 may need to load the model first
                if not wait_first_look(proc, adv_log, limit):
                    raise RuntimeError(f"advisor for {arm} did not start, see {out_dir / (adv_tag + '.out.txt')}")
                one = SimpleNamespace(mode=mode, level=level, jobs=args.jobs, scheduler=ARMS[arm]["scheduler"],
                                      run=r, seed=None, timeout=args.timeout, sample_every=15,
                                      cooldown=args.warmup, overwrite=False, keep=False,
                                      shift_after=args.shift_after,  # DEC7
                                      batch=batch_name(args.tag, cond, w, arm))
                rx.run(one)
                if proc.poll() is not None:
                    rec["advisor_note"] = f"advisor stopped early with code {proc.returncode}"
                rec["status"] = "ok"
            except KeyboardInterrupt:
                raise
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                rec.update({"status": "failed", "error": str(e)[:400]})
                failures.append((cond, w, r, arm))
                rx.cleanup()
            finally:
                stop_advisor(proc, stdout)
                rec["ended"] = datetime.now().isoformat()
                with manifest.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(rec) + "\n")
    finally:
        clear_conditions()
        try:
            reset_weights(args.tag)
        except Exception:  # noqa: BLE001
            pass
        rx.log(f"Pilot {args.tag} finished in {(time.time() - t_start) / 60:.1f} min. "
               f"Failed runs: {failures or 'none'}. Next: python pilot_report.py --tag {args.tag}")


if __name__ == "__main__":
    main()
