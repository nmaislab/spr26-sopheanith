# Failure tests: eksF

| Test | Arm | Jobs | Placed | Succeeded | Failed pods | Failed jobs | Never placed | On ip-192-168-48-70.us-west-2.compute.internal | All placed after | Reasons seen | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| badimage | K0 | 3 | 3 | 0 | 0 | 0 | 0 | 2 | 1.0 s | ContainerCreating |  |
| badimage | K1 | 3 | 3 | 0 | 0 | 0 | 0 | 2 | 5.0 s | ErrImagePull |  |
| configmap-deleted | K1 | 10 | 10 | 10 | 0 | 0 | 0 | 3 | 0.9 s | Completed |  |
| cordon | K0 | 10 | 10 | 10 | 0 | 0 | 0 | 0 | 0.9 s | Completed |  |
| cordon | K1 | 10 | 10 | 10 | 0 | 0 | 0 | 0 | 4.8 s | Completed |  |
| crash | K0 | 3 | 3 | 0 | 3 | 3 | 0 | 2 | 0.9 s | BackoffLimitExceeded, Error |  |
| crash | K1 | 3 | 3 | 0 | 3 | 3 | 0 | 2 | 5.0 s | BackoffLimitExceeded, Error |  |
| deadline | K0 | 3 | 0 | 0 | 0 | 3 | 0 | 0 | 0.9 s | DeadlineExceeded |  |
| deadline | K1 | 3 | 0 | 0 | 0 | 3 | 0 | 0 | 0.9 s | DeadlineExceeded |  |
| impossible | K0 | 11 | 10 | 10 | 0 | 0 | 1 | 5 | - | Completed, Unschedulable | stuck pod condition: Unschedulable (0/3 nodes are available: 3 Insufficient cpu. no new claims to deallocate, preemption: 0/3 ); FailedScheduling events: 2 |
| impossible | K1 | 11 | 10 | 10 | 0 | 0 | 1 | 4 | - | Completed, Unschedulable | stuck pod condition: Unschedulable (0/3 nodes are available: 3 insufficient cpu or memory); FailedScheduling events: 1 |
| llm-down | K3 | 10 | 10 | 10 | 0 | 0 | 0 | 3 | 4.8 s | Completed | LLM calls 2, failed 2, writes 0 |
| oom | K0 | 3 | 3 | 0 | 3 | 3 | 0 | 2 | 1.0 s | BackoffLimitExceeded, OOMKilled |  |
| oom | K1 | 3 | 3 | 0 | 3 | 3 | 0 | 2 | 0.9 s | BackoffLimitExceeded, OOMKilled |  |
| overload | K0 | 100 | 100 | 100 | 0 | 0 | 0 | 33 | 41.2 s | Completed |  |
| overload | K1 | 100 | 100 | 100 | 0 | 0 | 0 | 33 | 41.9 s | Completed |  |
| sched-down | K1 | 10 | 10 | 10 | 0 | 0 | 0 | 3 | 4.9 s | Completed | placed while down 0 |
| sched-restart | K1 | 20 | 20 | 20 | 0 | 0 | 0 | 6 | 8.8 s | Completed | deleted topsis-scheduler-85bc9946c7-qx8kq at 0.0 s |
| taint | K0 | 10 | 10 | 10 | 0 | 0 | 0 | 0 | 0.9 s | Completed |  |
| taint | K1 | 10 | 10 | 10 | 0 | 0 | 0 | 0 | 4.9 s | Completed |  |

What each test does:

- **impossible**: 1 job asks for 20 CPU (no node has that) + 10 normal L1 jobs. Does the stuck job block the others, and is the reason visible (pod condition / event)?
- **overload**: 100 L2 jobs at once (much more than fits). Are any jobs lost, how long is the queue?
- **cordon**: kubectl cordon minikube-m03, then 10 L1 jobs. A cordoned node must get no new pods.
- **taint**: Taint minikube-m03 with NoSchedule, then 10 L1 jobs. A tainted node must get no new pods.
- **oom**: 3 jobs that use 400 MB with a 128Mi limit. Expected: OOMKilled, recorded as a failure.
- **crash**: 3 jobs that exit with an error. Expected: Failed (Error), recorded as a failure.
- **badimage**: 3 jobs with an image name that does not exist. Expected: ErrImagePull / ImagePullBackOff, never runs.
- **deadline**: 3 L3 jobs with activeDeadlineSeconds=20 (they need about 90 s). Expected: DeadlineExceeded.
- **sched-restart**: TOPSIS only: delete the scheduler pod, then right away submit 20 L2 jobs. Do all jobs still get placed by the new scheduler pod, and how long is the gap?
- **sched-down**: TOPSIS only: scale the scheduler to 0, submit 10 L1 jobs, wait 60 s, scale back to 1. Jobs must wait, then all be placed.
- **configmap-deleted**: TOPSIS only: delete the weights ConfigMap, run 10 L1 jobs. The scheduler must keep the last good weights.
- **llm-down**: K3 only: advisor in llm mode pointed at an Ollama address that does not answer, 10 L1 jobs. Every LLM call fails, the fallback keeps the weights, scheduling goes on.
