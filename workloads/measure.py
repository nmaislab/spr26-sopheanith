"""Runs one workload and prints its measurements as a single JSON line.

Usage:  python measure.py small|medium|large

Every job in every experiment runs through this file, so the numbers are
collected the same way for TOPSIS and for the default scheduler.

Only the standard library is used, so the plain python:3.10-slim image works
with no extra installs.

The last line printed starts with RESULT_JSON so the collector script can find it
in the pod logs.
"""
import importlib
import json
import os
import resource
import sys
import time

WORKLOADS = {"small": "small", "medium": "medium", "large": "large", "fault": "fault"}  # fault: DEC1 failure tests


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in WORKLOADS:
        print("usage: python measure.py small|medium|large|fault")
        sys.exit(2)

    module = importlib.import_module(WORKLOADS[sys.argv[1]])

    start_epoch = time.time()
    wall_start = time.perf_counter()
    cpu_start = time.process_time()

    status = "succeeded"
    output = None
    error = None
    try:
        output = module.run()
    except Exception as exc:  # record the failure instead of losing it
        status = "failed"
        error = repr(exc)

    cpu_used = time.process_time() - cpu_start
    wall_used = time.perf_counter() - wall_start
    end_epoch = time.time()

    # ru_maxrss is in kilobytes on Linux
    peak_rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024

    result = {
        "pod_name": os.environ.get("POD_NAME"),
        "node_name": os.environ.get("NODE_NAME"),
        "scheduler": os.environ.get("SCHEDULER"),
        "experiment": os.environ.get("EXPERIMENT"),
        "job_index": os.environ.get("JOB_INDEX"),
        "level": module.LEVEL,
        "workload": module.NAME,
        "complexity": module.COMPLEXITY,
        "status": status,
        "error": error,
        "script_start_epoch": round(start_epoch, 4),
        "script_end_epoch": round(end_epoch, 4),
        "execution_time_s": round(wall_used, 4),
        "cpu_time_s": round(cpu_used, 4),
        # cpu_time / wall_time: 1.0 means one full core the whole time.
        # Lower than the CPU limit means the job was waiting or throttled.
        "cpu_utilization_cores": round(cpu_used / wall_used, 4) if wall_used > 0 else None,
        "peak_memory_mb": round(peak_rss_mb, 2),
        "output": output,
    }
    print("RESULT_JSON " + json.dumps(result), flush=True)
    sys.exit(0 if status == "succeeded" else 1)


if __name__ == "__main__":
    main()
