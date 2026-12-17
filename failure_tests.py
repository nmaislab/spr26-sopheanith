"""DEC1 failure tests: try to break the schedulers on purpose.

The professor's point (Nov 24): "no failures" is not a good sign for research,
we want to break the scheduler. These tests reproduce common Kubernetes job
failures (the kind people post about on Stack Overflow) and record what each
scheduler does. Every test runs on K0 (default scheduler) and on TOPSIS (K1,
fixed weights; K2/K3 use the same scheduler, only the weights differ), except
the ones that only make sense for one of them.

    python failure_tests.py --list
    python failure_tests.py --tag dec1 --tests impossible cordon taint oom crash badimage deadline
    python failure_tests.py --tag dec1 --tests sched-restart sched-down configmap-deleted llm-down
    python failure_tests.py --tag dec1 --all
    python failure_tests.py --tag dec1 --report

Results: results/failures/<tag>/<test>_<arm>.json, plus failures_report.md with
--report. Every test puts the cluster back the way it was (uncordon, untaint,
scale the scheduler back to 1, restore the weights), also after Ctrl+C.
"""
import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import experiments as cfg
import run_experiment as rx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "advisor"))
import reasonpod_advisor as adv  # noqa: E402

OUT = HERE / "results" / "failures"
TARGET_NODE = "minikube-m03"  # the node TOPSIS likes most when idle

TESTS = {
    "impossible": "1 job asks for 20 CPU (no node has that) + 10 normal L1 jobs. Does the stuck job block the "
                  "others, and is the reason visible (pod condition / event)?",
    "overload": "100 L2 jobs at once (much more than fits). Are any jobs lost, how long is the queue?",
    "cordon": f"kubectl cordon {TARGET_NODE}, then 10 L1 jobs. A cordoned node must get no new pods.",
    "taint": f"Taint {TARGET_NODE} with NoSchedule, then 10 L1 jobs. A tainted node must get no new pods.",
    "oom": "3 jobs that use 400 MB with a 128Mi limit. Expected: OOMKilled, recorded as a failure.",
    "crash": "3 jobs that exit with an error. Expected: Failed (Error), recorded as a failure.",
    "badimage": "3 jobs with an image name that does not exist. Expected: ErrImagePull / ImagePullBackOff, "
                "never runs.",
    "deadline": "3 L3 jobs with activeDeadlineSeconds=20 (they need about 90 s). Expected: DeadlineExceeded.",
    "sched-restart": "TOPSIS only: delete the scheduler pod, then right away submit 20 L2 jobs. Do all jobs "
                     "still get placed by the new scheduler pod, and how long is the gap?",
    "sched-down": "TOPSIS only: scale the scheduler to 0, submit 10 L1 jobs, wait 60 s, scale back to 1. "
                  "Jobs must wait, then all be placed.",
    "configmap-deleted": "TOPSIS only: delete the weights ConfigMap, run 10 L1 jobs. The scheduler must keep "
                         "the last good weights.",
    "llm-down": "K3 only: advisor in llm mode pointed at an Ollama address that does not answer, 10 L1 jobs. "
                "Every LLM call fails, the fallback keeps the weights, scheduling goes on.",
}
TOPSIS_ONLY = {"sched-restart", "sched-down", "configmap-deleted"}
K3_ONLY = {"llm-down"}


# ---------------------------------------------------------------- helpers
def jobs_manifest(run_id, arm, n, level="L1", tweak=None):
    sched = "default" if arm == "K0" else "topsis"
    items = []
    submit_ms = int(time.time() * 1000)
    for i in range(1, n + 1):
        j = rx.build_job(f"rp-{run_id}-{i:03d}", run_id, sched, level, run_id, i, submit_ms)
        if tweak:
            tweak(j, i)
        items.append(j)
    return {"apiVersion": "v1", "kind": "List", "items": items}


def container(job):
    return job["spec"]["template"]["spec"]["containers"][0]


def fault(kind, extra_env=None, limit_mem=None):
    def t(job, i):
        c = container(job)
        c["command"] = ["python", "-u", "measure.py", "fault"]
        c["env"] += [{"name": "FAULT", "value": kind}] + (extra_env or [])
        if limit_mem:
            c["resources"]["limits"]["memory"] = limit_mem
    return t


def pod_view(p):
    st = p.get("status", {})
    cond = next((c for c in st.get("conditions", []) if c["type"] == "PodScheduled"), {})
    waiting = next((cs["state"]["waiting"].get("reason") for cs in st.get("containerStatuses", [])
                    if cs.get("state", {}).get("waiting")), None)
    term = next((cs["state"]["terminated"].get("reason") for cs in st.get("containerStatuses", [])
                 if cs.get("state", {}).get("terminated")), None)
    return {"pod": p["metadata"]["name"], "job": p["metadata"].get("labels", {}).get("job-name"),
            "node": p["spec"].get("nodeName"), "phase": st.get("phase"),
            "scheduled_condition": cond.get("status"), "scheduled_reason": cond.get("reason"),
            "scheduled_message": (cond.get("message") or "")[:200],
            "waiting_reason": waiting, "terminated_reason": term, "pod_reason": st.get("reason"),
            "created": p["metadata"].get("creationTimestamp"), "scheduled_at": cond.get("lastTransitionTime")}


def watch(run_id, n, limit_s, stop_when="done"):
    """Poll the pods of this test until they are all finished (or stuck), or the time limit."""
    t0 = time.time()
    history = []
    while True:
        pods = rx.kubectl_json(["get", "pods", "-n", cfg.NAMESPACE, "-l", f"reasonpod/run-id={run_id}"])["items"]
        v = [pod_view(p) for p in pods]
        done = sum(x["phase"] in ("Succeeded", "Failed") for x in v)
        placed = sum(bool(x["node"]) for x in v)
        history.append({"t": round(time.time() - t0, 1), "pods": len(v), "placed": placed, "done": done})
        if stop_when == "done" and len(v) >= n and done >= n:
            break
        if stop_when == "placed" and len(v) >= n and placed >= n:
            break
        if time.time() - t0 > limit_s:
            break
        time.sleep(3)
    return v, history


def jobs_status(run_id):
    jobs = rx.kubectl_json(["get", "jobs", "-n", cfg.NAMESPACE, "-l", f"reasonpod/run-id={run_id}"])["items"]
    out = {}
    for j in jobs:
        conds = [f"{c['type']}:{c.get('reason')}" for c in j.get("status", {}).get("conditions", [])
                 if c.get("status") == "True"]
        out[j["metadata"]["name"]] = conds
    return out


def events_for(run_id):
    ev = rx.kubectl_json(["get", "events", "-n", cfg.NAMESPACE])["items"]
    keep = {}
    for e in ev:
        name = e.get("involvedObject", {}).get("name", "")
        if run_id in name:
            k = f"{e.get('reason')} ({e.get('source', {}).get('component') or e.get('reportingComponent')})"
            keep[k] = keep.get(k, 0) + e.get("count", 1)
    return keep


def scheduler_pod():
    pods = rx.kubectl_json(["get", "pods", "-n", "kube-system"])["items"]
    return next((p["metadata"]["name"] for p in pods if p["metadata"]["name"].startswith("topsis-scheduler")
                 and p["status"].get("phase") == "Running"), None)


def scheduler_log_lines(since_epoch, words):
    since = datetime.fromtimestamp(since_epoch - 2, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = rx.kubectl(["logs", "-n", "kube-system", "deploy/topsis-scheduler", f"--since-time={since}"],
                     check=False, timeout=120)
    return [ln for ln in out.splitlines() if any(w in ln for w in words)][-40:]


# ---------------------------------------------------------------- one test
def run_test(name, arm, tag, args):
    run_id = f"fail-{name}-{arm.lower()}-{datetime.now().strftime('%H%M%S')}"
    rec = {"test": name, "arm": arm, "what": TESTS[name], "run_id": run_id, "started": datetime.now().isoformat()}
    restore = []
    rx.log(f"=== failure test {name} on {arm} ({run_id}) ===")
    rx.cleanup()
    t_submit = time.time()
    proc = None
    try:
        if arm != "K0":
            adv.write_weights(list(adv.BASE), f"failtest-reset-{datetime.now().strftime('%H%M%S')}",
                              "failure test: equal weights", "failtest")
        n, limit, level, tweak, stop = 10, 120, "L1", None, "done"
        if name == "impossible":
            def tweak(job, i):  # noqa: E306
                if i == 1:
                    container(job)["resources"] = {"requests": {"cpu": "20", "memory": "64Mi"},
                                                   "limits": {"cpu": "20", "memory": "128Mi"}}
            n, limit = 11, 90
        elif name == "overload":
            n, limit, level = 100, 1500, "L2"
        elif name in ("cordon", "taint"):
            if name == "cordon":
                rx.kubectl(["cordon", TARGET_NODE])
                restore.append(["uncordon", TARGET_NODE])
            else:
                rx.kubectl(["taint", "nodes", TARGET_NODE, "reasonpod-test=1:NoSchedule", "--overwrite"])
                restore.append(["taint", "nodes", TARGET_NODE, "reasonpod-test=1:NoSchedule-"])
        elif name == "oom":
            n, tweak = 3, fault("memhog", [{"name": "MEMHOG_MB", "value": "400"}], "128Mi")
        elif name == "crash":
            n, tweak = 3, fault("crash")
        elif name == "badimage":
            def tweak(job, i):  # noqa: E306
                container(job)["image"] = "python:3.10-slim-does-not-exist"
            n, limit, stop = 3, 90, "placed"
        elif name == "deadline":
            def tweak(job, i):  # noqa: E306
                job["spec"]["activeDeadlineSeconds"] = 20
            n, limit, level = 3, 150, "L3"
        elif name == "sched-down":
            rx.kubectl(["-n", "kube-system", "scale", "deploy/topsis-scheduler", "--replicas=0"])
            restore.append(["-n", "kube-system", "scale", "deploy/topsis-scheduler", "--replicas=1"])
            limit = 240
        elif name == "sched-restart":
            n, limit, level = 20, 600, "L2"
        elif name == "configmap-deleted":
            before = adv.read_current_weights()
            rec["weights_before"] = before
            rx.kubectl(["-n", "kube-system", "delete", "configmap", "reasonpod-weights", "--ignore-not-found"])
            restore.append("weights")
        elif name == "llm-down":
            old = HERE / "results" / "advisor" / f"failtest_{tag}_llm-down.jsonl"
            if old.exists():
                old.unlink()
            cmd = [sys.executable, str(HERE / "advisor" / "reasonpod_advisor.py"), "--mode", "llm",
                   "--ollama", "http://127.0.0.1:9", "--llm-timeout", "5", "--interval", "10",
                   "--no-llm-check", "--tag", f"failtest_{tag}_llm-down"]
            (OUT / tag).mkdir(parents=True, exist_ok=True)
            adv_out = open(OUT / tag / "llm-down_advisor.out.txt", "w", encoding="utf-8")
            restore.append(("close", adv_out))
            proc = subprocess.Popen(cmd, stdout=adv_out, stderr=subprocess.STDOUT, cwd=str(HERE))
            time.sleep(8)
            rec["advisor_running"] = proc.poll() is None

        rx.sync_workload_code()
        t_submit = time.time()
        if name == "sched-restart":
            # DEC1 fix: delete the scheduler pod right BEFORE submitting, so the jobs really
            # wait for the new scheduler pod (on Nov 27 all 20 were placed before the delete)
            sp = scheduler_pod()
            rec["deleted_scheduler_pod"] = sp
            if sp:
                rx.kubectl(["-n", "kube-system", "delete", "pod", sp, "--wait=false"])
            t_submit = time.time()
            rec["scheduler_deleted_at_s"] = 0.0
        rx.kubectl(["apply", "-f", "-"], input_text=json.dumps(jobs_manifest(run_id, arm, n, level, tweak)))
        rx.log(f"  submitted {n} jobs")
        if name == "sched-down":
            time.sleep(60)
            v, _ = watch(run_id, n, 1, "done")
            rec["placed_while_down"] = sum(bool(x["node"]) for x in v)
            rx.kubectl(["-n", "kube-system", "scale", "deploy/topsis-scheduler", "--replicas=1"])
            restore.remove(["-n", "kube-system", "scale", "deploy/topsis-scheduler", "--replicas=1"])
            rec["scheduler_back_at_s"] = round(time.time() - t_submit, 1)
        pods, history = watch(run_id, n, limit, stop)
        rec.update({"jobs": n, "pods": pods, "history": history[-60:], "job_conditions": jobs_status(run_id),
                    "events": events_for(run_id), "watched_s": round(time.time() - t_submit, 1)})
        nodes = {}
        for x in pods:
            if x["node"]:
                nodes[x["node"]] = nodes.get(x["node"], 0) + 1
        jc = rec["job_conditions"]
        rec["summary"] = {
            "jobs_failed": sum(any(c.startswith("Failed:") for c in v) for v in jc.values()),
            "job_fail_reasons": sorted({c.split(":", 1)[1] for v in jc.values() for c in v if c.startswith("Failed:")}),
            "first_placed_s": next((h["t"] for h in history if h["placed"] > 0), None),
            "all_placed_s": next((h["t"] for h in history if h["placed"] >= n), None),
            "placed": sum(bool(x["node"]) for x in pods),
            "succeeded": sum(x["phase"] == "Succeeded" for x in pods),
            "failed": sum(x["phase"] == "Failed" for x in pods),
            "never_placed": sum(not x["node"] for x in pods),
            "nodes": nodes,
            "on_target_node": nodes.get(TARGET_NODE, 0),
            "reasons": sorted({r for x in pods for r in (x["scheduled_reason"], x["waiting_reason"],
                                                          x["terminated_reason"], x["pod_reason"]) if r}),
        }
        if arm != "K0":
            rec["scheduler_log"] = scheduler_log_lines(t_submit, ["WAIT", "SEVERE", "Failed", "WEIGHTS", "fallback",
                                                                  "Exception", "rejected"])
        if name == "configmap-deleted":
            rec["weights_in_scheduler"] = [ln for ln in rec.get("scheduler_log", []) if "WEIGHTS" in ln][-5:]
        if proc is not None:
            log = HERE / "results" / "advisor" / f"failtest_{tag}_llm-down.jsonl"
            looks = [json.loads(ln) for ln in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
            rec["llm_calls"] = sum(1 for r in looks if "llm" in r)
            rec["llm_failures"] = sum(1 for r in looks if "llm" in r and not r["llm"].get("valid"))
            rec["advisor_writes"] = sum(1 for r in looks if r.get("written"))
        rec["status"] = "ok"
    except Exception as e:  # noqa: BLE001
        rec.update({"status": "error", "error": str(e)[:500]})
        rx.log(f"  ERROR {e}")
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
        for r in restore:
            try:
                if isinstance(r, tuple):
                    r[1].close()
                elif r == "weights":
                    adv.write_weights(list(adv.BASE), f"failtest-restore-{datetime.now().strftime('%H%M%S')}",
                                      "restored after configmap-deleted test", "failtest")
                else:
                    rx.kubectl(r, check=False)
            except Exception as e:  # noqa: BLE001
                rx.log(f"  WARNING could not restore {r}: {e}")
        rx.cleanup(wait=True)
        rec["ended"] = datetime.now().isoformat()
    out = OUT / tag
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{name}_{arm}.json").write_text(json.dumps(rec, indent=2), encoding="utf-8")
    s = rec.get("summary", {})
    rx.log(f"  {name} {arm}: placed {s.get('placed')}, succeeded {s.get('succeeded')}, failed {s.get('failed')}, "
           f"never placed {s.get('never_placed')}, nodes {s.get('nodes')}, reasons {s.get('reasons')}")
    return rec


def report(tag):
    out = OUT / tag
    rows = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(out.glob("*_K*.json"))]
    md = [f"# Failure tests: {tag}", "", "| Test | Arm | Jobs | Placed | Succeeded | Failed pods | Failed jobs | "
          f"Never placed | On {TARGET_NODE} | All placed after | Reasons seen | Notes |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        s = r.get("summary", {})
        notes = []
        if r["test"] == "impossible":
            stuck = next((p for p in r.get("pods", []) if p["job"] and p["job"].endswith("-001")), {})
            notes.append(f"stuck pod condition: {stuck.get('scheduled_reason') or 'none'}"
                         + (f" ({stuck.get('scheduled_message')[:90]})" if stuck.get("scheduled_message") else ""))
            fs = {k: v for k, v in r.get("events", {}).items() if k.startswith("FailedScheduling")}
            notes.append(f"FailedScheduling events: {sum(fs.values()) if fs else 0}")
        if r["test"] == "sched-down":
            notes.append(f"placed while down {r.get('placed_while_down')}")
        if r["test"] == "sched-restart":
            notes.append(f"deleted {r.get('deleted_scheduler_pod')} at {r.get('scheduler_deleted_at_s')} s")
        if r["test"] == "llm-down":
            notes.append(f"LLM calls {r.get('llm_calls')}, failed {r.get('llm_failures')}, writes {r.get('advisor_writes')}")
        if r.get("status") != "ok":
            notes.append(f"ERROR {r.get('error')}")
        reasons = sorted(set(s.get("reasons", [])) | set(s.get("job_fail_reasons", [])))
        aps = s.get("all_placed_s")
        md.append(f"| {r['test']} | {r['arm']} | {r.get('jobs')} | {s.get('placed')} | {s.get('succeeded')} | "
                  f"{s.get('failed')} | {s.get('jobs_failed', '-')} | {s.get('never_placed')} | "
                  f"{s.get('on_target_node')} | {'-' if aps is None else str(aps) + ' s'} | "
                  f"{', '.join(reasons)} | {'; '.join(notes)} |")
    md += ["", "What each test does:", ""] + [f"- **{k}**: {v}" for k, v in TESTS.items()]
    text = "\n".join(md) + "\n"
    (out / "failures_report.md").write_text(text, encoding="utf-8")
    print(text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="dec1")
    ap.add_argument("--tests", nargs="+", choices=list(TESTS))
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--arms", nargs="+", choices=["K0", "K1", "K3"], default=["K0", "K1"],
                    help="K1 stands for the TOPSIS scheduler; llm-down always runs as K3")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--target-node", help="DEC7: node to cordon/taint (on EKS use a real node name)")
    args = ap.parse_args()
    global TARGET_NODE
    if args.target_node:
        TARGET_NODE = args.target_node
    if args.list:
        for k, v in TESTS.items():
            print(f"{k:<18} {v}")
        return
    if args.report:
        report(args.tag)
        return
    tests = list(TESTS) if args.all else (args.tests or [])
    if not tests:
        sys.exit("give --tests ... or --all (see --list)")
    for t in tests:
        arms = ["K3"] if t in K3_ONLY else [a for a in args.arms if a != "K3"]
        if t in TOPSIS_ONLY:
            arms = [a for a in arms if a != "K0"]
        for arm in arms:
            run_test(t, arm, args.tag, args)
    report(args.tag)


if __name__ == "__main__":
    main()
