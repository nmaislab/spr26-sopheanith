# Dec 7 run log

Write down each run: date, what I ran (exact command), result, and any problem.

## Tue Dec 1 afternoon (EKS)
- Set up the Dec7 folder. AWS CLI 2.43.1 + eksctl 0.232.0, IAM user reasonpod-admin, us-west-2, quota 16 (asked 32), $20 budget.
- 2.3 image pushed to ECR (digest sha256:a111c514...373d8). cluster.yaml dry run OK.
- 12:48 eksctl create cluster, ready 13:01 (3 x m5.xlarge, 3920m / about 14793Mi each, K8s v1.34.12).
- Smoke test 10 x L1: K0 10/10, TOPSIS 10/10, TIMING 10/10.
- G1 passed: CPU-first weights -> CPU-hot node last (0.15), 0 jobs; memory-first -> memory-hot node last (0.14), 0 jobs.
- G2 passed: rule reached target in 3 updates, 10/10 jobs on the idle node. Advisor look about 3 s, write about 1.9 s (laptop to AWS).
- Conditions resized for EKS (moderate/competitive), checked: CPU-hot 80%, mem-hot 81%, mixed 54/50.
- Pilot eksA (competitive x L3/conflict x K0/K1/K2, 40 jobs, 1 run): 240 jobs, 0 failures. L3 flow 94.0/94.3/96.0 s,
  conflict 14.8/15.6/16.1 s. Problems: CSV crash (fixed), 9/40 TIMING lost (fixed in 2.4).
- 13:47 to 13:56 cluster deleted. Cost about $0.75.
- Full details: project doc claude/dec7-cloud-setup-log.md

## Tue Dec 1 evening (laptop + Bedrock, no cluster)
- AWS says the vCPU 32 request needs manual review. GPU quota (G instances) is 0, asked for 4 at 18:36.
- weights-2.4 (quiet logs): getEligibleNodes per-node lines -> logger.fine, logging.properties com.scheduler.level=INFO.
  - Minikube test (competitive-minikube + 40 L3, batch mk_24_check): TIMING 40/40, 2,761 log lines in 10 min
    (2.3 on EKS: 43,340 lines in 3 min). Decision 1.09 ms (filter 0.18 + TOPSIS 0.86).
  - Pushed to ECR: weights-2.4 digest sha256:a22845d689f1fa53809b9a900e0696292935836ce7b77a8ed90977035134eb72
  - cloud\scheduler.yaml now uses 2.4.
- LLMs on Bedrock (Oregon): mistral.ministral-3-8b-instruct and qwen.qwen3-32b-v1:0 (no Qwen3 8B on Bedrock).
  Endpoint https://bedrock-runtime.us-west-2.amazonaws.com/openai/v1/chat/completions, key in $env:REASONPOD_LLM_KEY.
- First test (v2, 1 repeat, t=0, Nov 22 cases):
  - Ministral 3 8B: median 0.82 s, valid 4/4, sensible 2/3, distance from K2 0.531.
  - Qwen3 32B: median 0.77 s, valid 4/4, sensible 1/3, distance 0.569.
  - Files: results\llm_eval\20261201_184314_v2_t0* and 20261201_184327_v2_t0*.
- Full details and observations: project doc claude/dec7-weights-2.4-and-bedrock-llms.md
- Temperature test (t 0/0.5/1/1.5/2, 5 repeats, no seed): best at t=0 (Ministral 14/15 sensible, Qwen 13/15).
  Spread triples to t=2. Ministral rambles at t>=1.5 (up to ~4,800 tokens, 14-18 s) and gives 4 invalid answers at t=2
  (negative weights, sum 0, caught by the check). Qwen stays 20/20 valid, ~0.8 s.
- Seed 42 at t=0: still not repeatable on Bedrock (spread Ministral 0.147, Qwen 0.08; 2-4 different answers of 5).
  K3 settings: t=0, seed 42, same smoothing.
- 18:56 live K3 check on Minikube with Bedrock Ministral (--once --dry-run): LLM ready (first answer 0.44 s),
  answer 0.817 s -> 0,0,0.5,0.2,0.3 on a QUIET cluster (7% CPU max). Reason "CPU is the more scarce resource".
  Look 337 ms (Minikube, local). Works end to end.
