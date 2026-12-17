# ReasonPod: Adaptive Multi-Criteria Kubernetes Scheduling with LLM-Guided Weight Selection

**Student:** Sopheanith Ny
**Faculty advisor:** Dr. Eyhab Al-Masri
**Committee member:** Dr. Orlando Baiocchi
**Lab:** NMAIS Lab, School of Engineering and Technology, University of Washington Tacoma
**Release:** `v1.0-capstone` (the version the capstone report describes)

ReasonPod keeps a TOPSIS scheduler for Kubernetes (built from the lab's GreenCube code) but lets its five criteria weights change while the cluster runs. A weight advisor looks at the cluster every 15 seconds, picks new weights (fixed, a simple rule, or an LLM on Amazon Bedrock), checks and smooths them, and writes them to a ConfigMap. The scheduler reads the ConfigMap every cycle, so TOPSIS still makes every placement and the LLM never sits on the job path.

## Main result

Across 236 runs and 8,720 jobs on AWS EKS, fixed, rule, and LLM weights were never significantly different, and no TOPSIS setup was faster than the default Kubernetes scheduler. The report explains why: the room check removes most choices before ranking, TOPSIS only sees what jobs request (not what they use), and the TOPSIS scheduler picks up jobs about 1 second later than the default.

## What is in this repository

| Path | What it is |
|---|---|
| `topsis-scheduler-weights-2.3/` | TOPSIS scheduler (Java) with cordon, taint, node selector and Unschedulable fixes. Every change from GreenCube is marked in the source. |
| `topsis-scheduler-weights-2.4/` | Same as 2.3 with quieter logs. **This is the version used in every cloud run.** Has the Dockerfile and `rbac-update.yaml`. |
| `advisor/reasonpod_advisor.py` | Weight advisor: `--mode fixed`, `rule`, or `llm`, with validation, smoothing, fallback, and a JSON log of every look. |
| `advisor/llm_eval.py` | Offline LLM test, prompts v1 and v2, and the JSON answer schema. |
| `advisor/weights_trail.py` | Joins the advisor log and the scheduler log: which weight version placed which pods. |
| `cloud/` | eksctl cluster files (`cluster.yaml` 3 equal nodes, `cluster-hetero.yaml` 6 mixed nodes) and the scheduler deployment (`scheduler.yaml`, image pinned by digest). Minikube files are kept for development. |
| `load/` | Background pods that create the moderate and competitive load levels. |
| `workloads/` | Job code (L1, L2, L3, and the fault job used by the failure tests). |
| `pilot.py` | Runs every scenario for all setups (K0 to K3), rotates the order, resumes if stopped, writes a manifest and a report. |
| `run_experiment.py` | Submits one batch of jobs and collects per pod records. Used by `pilot.py`. |
| `failure_tests.py` | The 12 failure tests (E5). |
| `trace_report.py`, `pilot_report.py` | Reports from saved runs. |
| `analysis/` | `make_tables.py` (Tables IX to XIV), `stats_tests.py` (Table XV and Appendix A), and their outputs. |
| `figures/` | `make_figures.py` (Figs. 3 to 7), `make_fig1_architecture.py` (Fig. 1 and an editable diagrams.net file), and the figures. See `figures/README.md`. |
| `results/` | Raw data from every run. See `DATA.md`. |
| `notes/` | Run log and node lists from each cluster. |
| `archive/spring-2026/` | Earlier work (Minikube TOPSIS vs default, first workloads). Not part of the final results. |

## Rebuild every figure, table, and statistic (no cluster needed)

This only reads saved data in `results/`. It takes about a minute.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt

python figures/make_fig1_architecture.py   # Fig. 1 (+ figures/fig1_architecture.drawio)
python figures/make_figures.py             # Figs. 3 to 7 and their CSV data
python analysis/make_tables.py             # Tables IX to XIV -> analysis/tables/
python analysis/stats_tests.py             # Table XV and all 76 comparisons -> analysis/stats_tests.csv / .md
```

`analysis/stats_tests.md` is the same table as Appendix A of the report. Fig. 2 (the LLM prompt and answer) is copied from `results/advisor/pilot_eksH_relaxed_L3_r4_K3.jsonl`.

## Run it on AWS EKS

### Prerequisites

| Tool | Version used |
|---|---|
| AWS account with EKS, ECR, and Amazon Bedrock in `us-west-2` | Bedrock models: `mistral.ministral-3-8b-instruct`, `qwen.qwen3-32b-v1:0` |
| AWS CLI | 2.43.1 |
| eksctl | 0.232.0 |
| kubectl | 1.34 |
| Docker | 28 (builds the scheduler; Java 17 and Maven run inside the build) |
| Python | 3.12 (3.10 also works for the analysis scripts) |

You need an IAM user with permission for EKS, EC2, ECR, and Bedrock, set up with `aws configure` (region `us-west-2`), and a Bedrock API key. **Never put keys in the repository.** The advisor reads the Bedrock key from an environment variable:

```powershell
$env:REASONPOD_LLM_KEY = "<your Bedrock API key>"     # PowerShell
# export REASONPOD_LLM_KEY="<your Bedrock API key>"   # bash
```

A 3 node cluster costs roughly $0.70 per hour. Set an AWS budget alert, and delete the cluster after every session.

### 1. Create the cluster (about 13 minutes)

```bash
eksctl create cluster -f cloud/cluster.yaml          # 3 x m5.xlarge (E1, E2, E3, E5)
# or: eksctl create cluster -f cloud/cluster-hetero.yaml   # 2 x c5, 2 x m5, 2 x r5 (E4)
kubectl get nodes
```

### 2. Build and push the scheduler image

```bash
cd topsis-scheduler-weights-2.4
docker build -t topsis-scheduler:weights-2.4 .
aws ecr create-repository --repository-name topsis-scheduler --region us-west-2
aws ecr get-login-password --region us-west-2 | docker login --username AWS --password-stdin <AWS_ACCOUNT_ID>.dkr.ecr.us-west-2.amazonaws.com
docker tag topsis-scheduler:weights-2.4 <AWS_ACCOUNT_ID>.dkr.ecr.us-west-2.amazonaws.com/topsis-scheduler:weights-2.4
docker push <AWS_ACCOUNT_ID>.dkr.ecr.us-west-2.amazonaws.com/topsis-scheduler:weights-2.4
cd ..
```

In `cloud/scheduler.yaml`, replace `<AWS_ACCOUNT_ID>` with your account ID and the digest with the one `docker push` printed. The image used for every run in the report had digest `sha256:a22845d689f1fa53809b9a900e0696292935836ce7b77a8ed90977035134eb72`.

### 3. Deploy the scheduler and the weights ConfigMap

```bash
kubectl apply -f topsis-scheduler-weights-2.4/rbac-update.yaml
kubectl apply -f cloud/scheduler.yaml
kubectl -n kube-system rollout status deployment/topsis-scheduler
kubectl -n kube-system get configmap reasonpod-weights -o yaml
```

### 4. Point the load files at the new nodes

Node names change every time a cluster is created. The background pods in `load/conditions/moderate.yaml` and `competitive.yaml` are pinned with `nodeName`, so replace the three node names there with the ones from `kubectl get nodes` (the first is the mixed node, then the CPU-hot node, then the memory-hot node).

### 5. Run one experiment

Example: the main comparison (E1) for one load level and one workload, all four setups, one run:

```bash
python pilot.py --tag demo --conditions moderate --workloads L3 --arms K0 K1 K2 K3 --jobs 40 --runs 1 --real-cpu 0 --provider openai --api-url https://bedrock-runtime.us-west-2.amazonaws.com/openai/v1/chat/completions --model mistral.ministral-3-8b-instruct
```

`pilot.py` starts the right advisor for each setup, waits 45 s, submits the jobs, collects the results, and stops the advisor. Results go to `results/pilot/demo/` (summary and report), `results/topsis/pilot_demo/<condition>_<workload>/<arm>/` and `results/default/pilot_demo/<condition>_<workload>/` (per pod records, and scheduler logs in `scheduler_logs/`), and `results/advisor/` (advisor logs). Add `--plan-only` to see what it will run first.

The exact command for every experiment in the report is the first line of each `results/pilot/<tag>/manifest.jsonl`. For K3 with Qwen use `--model qwen.qwen3-32b-v1:0`. For the load change test add `--workloads shift --shift-after 60`.

Trace one placement back to its weights:

```bash
python advisor/weights_trail.py --advisor-log results/advisor/<advisor log>.jsonl --scheduler-log results/topsis/pilot_<tag>/<condition>_<workload>/<arm>/scheduler_logs/<log>.log
```

Failure tests (E5): `python failure_tests.py --list`, then `python failure_tests.py --all --tag mytest --target-node <node name>`.

### 6. Tear down (do not skip)

```bash
eksctl delete cluster -f cloud/cluster.yaml     # or cluster-hetero.yaml
```

Check the EC2 and EKS consoles afterward to make sure nothing is left running.

## Experiments in the report and where their data is

| Report | Tag in `results/` | What |
|---|---|---|
| E1 | `eksB`, `eksB_qwen` | Equal nodes, moderate and competitive, L3 and conflict, 5 runs |
| E2 | `eksC` | Equal nodes, relaxed, L1 to L3, 3 runs |
| E3 | `eksE4`, `eksE4_qwen` | Equal nodes, load change in the middle of the run, 8 runs |
| E4 | `eksH` | 6 mixed nodes (2 clusters), L3, conflict, load change, 5 runs |
| E5 | `failures/eksF` | 12 failure tests |
| Offline LLM tests | `llm_eval/`, `llm_eval_local/` | Cloud models (temperature test) and 7 local models |

`eksA` and the `*_smoke`, `eks_g*`, and `mk_*` folders are setup checks and are not used in the report.

## Handoff: known issues and next steps

- **Job pickup:** the scheduler checks for new pods once per second and reads the whole cluster each time. This costs every job about 1 to 1.5 s and is the main gap to the default scheduler. An event-driven queue (watch API) is the first thing to change.
- **Requests, not real use:** TOPSIS, the room check, and the advisor all use resource requests. On mixed nodes this packed memory-heavy jobs on the 32 GB nodes. A usage-aware criterion (metrics-server is already read by the advisor) is the second thing to try.
- **Prompt says all nodes are the same type:** prompt v2 in `advisor/llm_eval.py` states this. It was wrong for the mixed-node runs. Fix it before testing mixed nodes again.
- **Workload metadata:** the LLM only sees cluster state, the same as the rule. Giving it task type, latency sensitivity, and priority is a natural next test.
- **Advisor runs on a laptop:** each look and write takes about 2.5 to 3.3 s over the internet. Running the advisor inside the cluster or on EC2 would cut this.
- **Bedrock is not fully repeatable** even at temperature 0 with a seed.
- **Node names in `load/conditions/*.yaml`** must be updated after every new cluster.
- **Energy** is an estimated criterion and was not measured.

## Report and appendix

The capstone report (IEEE format) describes all of this. Appendix A of the report lists all 76 significance tests; the same table is in `analysis/stats_tests.md` and `analysis/stats_tests.csv`.
