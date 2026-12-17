# TOPSIS scheduler, weights 2.4

## WEIGHTS 2.4 (Dec 1, 2026)
Only logging changes. getEligibleNodes per-node lines (resource needs, "Evaluating node", CPU/Memory totals,
"not eligible", "Required: ...", skipped cordoned/taint/selector, eligible counts) moved from info/warning to
fine, and logging.properties sets com.scheduler.level=INFO so they are hidden. Reason: on EKS the scheduler
printed 43,340 lines (5.1 MB) in 3 minutes with 31 pods waiting, the container log rotated, and 9 of 40
TIMING lines were lost. Scheduling logic is exactly the same as 2.3.

Weights 2.3 = weights 2.2 + fixes for the bugs the Dec 1 failure tests found
(marked "WEIGHTS 2.3" in the code). The TOPSIS math and the weights are unchanged.

1. Cordoned nodes are skipped (node.spec.unschedulable). 2.2 put all 10 test
   jobs on a cordoned node; kube-scheduler put none there.
2. Taints are respected: a node with a NoSchedule or NoExecute taint the pod does
   not tolerate is skipped (normal Kubernetes toleration rules). 2.2 ignored taints.
3. The pod's nodeSelector must match the node labels (not tested yet).
4. A pod that cannot be placed is marked like kube-scheduler does: pod condition
   PodScheduled=False, reason Unschedulable, with a message such as
   "0/3 nodes are available: 1 cordoned, 2 insufficient cpu or memory", plus one
   FailedScheduling event. 2.2 only wrote WAIT lines in its own log.
5. The WAIT log line is written on the 1st try and then every 30 tries (was every
   1 s cycle, which made the log rotate under heavy load and lose TIMING lines).

Needs one more RBAC permission (patch pods/status), so apply the RBAC again.

Build and deploy (from the Dec1 folder):
    kubectl apply -f topsis-scheduler-weights-2.4\rbac-update.yaml
    cd topsis-scheduler-weights-2.4
    docker build -t topsis-scheduler:weights-2.4 .
    minikube image load topsis-scheduler:weights-2.4
    cd ..
    kubectl -n kube-system set image deployment/topsis-scheduler scheduler=topsis-scheduler:weights-2.4
    kubectl -n kube-system rollout status deployment/topsis-scheduler

Roll back: kubectl -n kube-system set image deployment/topsis-scheduler scheduler=topsis-scheduler:weights-2.2

# (from 2.2)

# TOPSIS scheduler, weights 2.2

Weights 2.2 = weights 2.1 + one fix (marked "WEIGHTS 2.2" in the code):
the pod annotations are now saved. The old code sent a merge-style body to
patchNamespacedPod, but the Java client sends patches as JSON Patch, so
Kubernetes rejected every annotation (that is why the timing annotations were
always empty, even with the old image). 2.2 sends a real JSON Patch.

Also run the scheduler without the tight CPU limit from GreenCube's
scheduler-deployment.yaml (limit 200m). With 200m, Linux pauses the scheduler
for up to about 80 ms at a time when it uses more than 20 ms of CPU in a 100 ms
window, which showed up as about 80 to 100 ms spikes in the timing.

Everything below is the same as 2.1 (replace weights-2.1 with weights-2.2 in commands).

# (from 2.1)

Improve 2.0 plus two things for the Nov 24 deliverable. The TOPSIS math is the
same. Every new change is marked "WEIGHTS 2.1" in
src/main/java/com/scheduler/TopsisScheduler.java (the 2.0 changes are still
marked "IMPROVED").

1. Weights from a ConfigMap (gate G1)
   - The 5 weights are read from ConfigMap kube-system/reasonpod-weights
     (keys: execution_time, energy, free_cpu, free_memory, balance, version).
   - Checked before use: all 5 present, real numbers, not negative, not all zero.
     Then scaled so they add up to exactly 1.
   - Bad or missing ConfigMap -> keeps the last good weights, or 0.2 each if there
     never were good ones. The log says "WEIGHTS rejected (...)".
   - Read once per cycle that has pods to place, and every 10 s when idle.
   - The room check (filter) still runs before TOPSIS, so weights can never send
     a pod to a node without enough CPU or memory.
   - Each pod gets annotations with the weights used, where they came from, and
     the full node ranking. The log prints a "RANKING" line per pod.

2. Exact timing (for the timing trace)
   - Durations use System.nanoTime() (sub-millisecond), not whole ms.
   - One "TIMING" line per pod with raw timestamps (epoch ms): submitted (from the
     test runner), created (Kubernetes, whole seconds), first seen by the
     scheduler, decision start, bound; and durations: cluster read, nodes read,
     weights read, filter, TOPSIS math, bind, event, annotate; plus attempts.
   - Bind and the Scheduled event are timed separately. A failed event no longer
     counts as a failed placement.
   - When the cluster is full, one short "WAIT" line instead of a stack trace.

## Build and deploy (PowerShell, inside this folder)

    kubectl apply -f rbac-update.yaml
    kubectl apply -f weights\weights-equal.yaml
    docker build -t topsis-scheduler:weights-2.2 .
    minikube image load topsis-scheduler:weights-2.2
    kubectl -n kube-system set image deployment/topsis-scheduler scheduler=topsis-scheduler:weights-2.2
    kubectl -n kube-system rollout status deployment/topsis-scheduler
    kubectl -n kube-system logs deploy/topsis-scheduler --tail=20

The log should show: WEIGHTS in use: 0.2000,0.2000,0.2000,0.2000,0.2000 source=configmap version=weights-equal

## Change the weights

    kubectl apply -f weights\weights-cpu.yaml       (free CPU counts most)
    kubectl apply -f weights\weights-memory.yaml    (free memory counts most)
    kubectl apply -f weights\weights-equal.yaml     (0.2 each, like the original)
    kubectl apply -f weights\weights-bad.yaml       (bad on purpose, tests the fallback)

## Make the nodes different (for the weights demo)

    kubectl apply -f load\uneven-requests.yaml
    kubectl delete namespace reasonpod-load          (remove when done)

## Switch between versions

    Repo code:    kubectl -n kube-system set image deployment/topsis-scheduler scheduler=topsis-scheduler:repo
    Improve 2.0:  kubectl -n kube-system set image deployment/topsis-scheduler scheduler=topsis-scheduler:improve-2.0
    Weights 2.1:  kubectl -n kube-system set image deployment/topsis-scheduler scheduler=topsis-scheduler:weights-2.2
