"""Experiment settings shared by every script.

Change job levels, job counts, or numbering here, never inside the runner,
so every run uses the same definitions.
"""

# Job levels. Each level points to a file in workloads/ and has fixed
# Kubernetes resource settings, so every run of a level is identical.
LEVELS = {
    "L1": {
        "workload": "small",          # workloads/small.py
        "description": "Linear regression, 10,000 points, one pass",
        "task_size": "small",         # GreenCube annotation hints (read by TOPSIS)
        "task_loc": "110",
        "cpu_request": "100m", "mem_request": "64Mi",
        "cpu_limit": "500m", "mem_limit": "128Mi",
    },
    "L2": {
        "workload": "medium",
        "description": "Linear regression, 500,000 points, gradient descent, 20 epochs",
        "task_size": "scalable",
        "task_loc": "185",
        "cpu_request": "250m", "mem_request": "256Mi",
        "cpu_limit": "1000m", "mem_limit": "512Mi",
    },
    "L3": {
        "workload": "large",
        "description": "CNN inference, 120 images of 32x32, pure Python",
        "task_size": "distributed",
        "task_loc": "435",
        "cpu_request": "500m", "mem_request": "512Mi",
        "cpu_limit": "1000m", "mem_limit": "1Gi",
    },
    # "L4" goes here once we pick the pyperformance benchmark.
}

# DEC1: job types for the CPU vs memory conflict mix (mode "conflict").
# Same code as L2 (workloads/medium.py, about 11 s), only the REQUESTS differ,
# so one type needs a lot of CPU and little memory, the other the opposite.
# Kept out of LEVELS on purpose, so the old hybrid mixes do not change.
CONFLICT_LEVELS = {
    "LC": {
        "workload": "medium",
        "description": "CPU heavy request: L2 code, asks for 1 CPU and 128Mi",
        "task_size": "scalable", "task_loc": "185",
        "cpu_request": "1000m", "mem_request": "128Mi",
        "cpu_limit": "1000m", "mem_limit": "512Mi",
    },
    "LM": {
        "workload": "medium",
        "description": "Memory heavy request: L2 code, asks for 100m and 1Gi",
        "task_size": "scalable", "task_loc": "185",
        "cpu_request": "100m", "mem_request": "1Gi",
        "cpu_limit": "1000m", "mem_limit": "1536Mi",
    },
}
# DEC7 (E4): job types for the mid-run shift (mode "shift"). Same code as L3 (CNN,
# about 32 s on EKS), only the REQUESTS differ. The first half of a run is memory
# heavy (SM), the second half, sent --shift-after seconds later, is CPU heavy (SC),
# so the scarce resource changes during the run and the weights have to adapt.
SHIFT_LEVELS = {
    "SM": {
        "workload": "large",
        "description": "Shift phase 1, memory heavy: L3 code, asks for 100m and 2Gi",
        "task_size": "distributed", "task_loc": "435",
        "cpu_request": "100m", "mem_request": "2Gi",
        "cpu_limit": "1000m", "mem_limit": "2560Mi",
    },
    "SC": {
        "workload": "large",
        "description": "Shift phase 2, CPU heavy: L3 code, asks for 1500m and 128Mi",
        "task_size": "distributed", "task_loc": "435",
        "cpu_request": "1500m", "mem_request": "128Mi",
        "cpu_limit": "1500m", "mem_limit": "1Gi",
    },
}
JOB_TYPES = {**LEVELS, **CONFLICT_LEVELS, **SHIFT_LEVELS}   # every job type build_job can make

JOB_COUNTS = [10, 20, 40, 80, 160, 320]

# Fixed experiment numbers so file names always match between schedulers:
#   L1 unified -> exp01..06, L2 -> exp07..12, L3 -> exp13..18,
#   L4 (reserved) -> exp19..24, hybrid -> exp25..30
UNIFIED_BLOCK_START = {"L1": 1, "L2": 7, "L3": 13, "L4": 19}
HYBRID_BLOCK_START = 25
CONFLICT_BLOCK_START = 31  # DEC1: conflict mix -> exp31..36
SHIFT_BLOCK_START = 37     # DEC7: mid-run shift -> exp37..42

SCHEDULERS = ["topsis", "default"]          # what run_all compares by default
TOPSIS_SCHEDULER_NAME = "topsis-scheduler"
# Custom schedulers: short name used in commands and folders -> schedulerName in the pod
CUSTOM_SCHEDULERS = {
    "topsis": TOPSIS_SCHEDULER_NAME,
    "simple": "simple-scheduler",           # random / first-fit comparison scheduler
}
ALL_SCHEDULERS = list(CUSTOM_SCHEDULERS) + ["default"]

NAMESPACE = "default"
CONFIGMAP_NAME = "reasonpod-workloads"
IMAGE = "python:3.10-slim"


def experiment_number(mode, level, jobs):
    """Main experiments (10..320 jobs) get a fixed number. Anything else,
    like the 1 job troubleshooting test, returns None and is named 'test'."""
    if jobs not in JOB_COUNTS:
        return None
    idx = JOB_COUNTS.index(jobs)
    if mode == "unified":
        return UNIFIED_BLOCK_START[level] + idx
    if mode == "conflict":
        return CONFLICT_BLOCK_START + idx
    if mode == "shift":
        return SHIFT_BLOCK_START + idx
    return HYBRID_BLOCK_START + idx


def result_file_name(mode, level, jobs, run):
    exp = experiment_number(mode, level, jobs)
    level_tag = level if mode == "unified" else {"conflict": "LCLM", "shift": "SMSC"}.get(mode, "mixed")
    prefix = f"exp{exp:02d}" if exp is not None else "test"
    return f"{prefix}_{level_tag}_{mode}_{jobs}jobs_run{run}"
