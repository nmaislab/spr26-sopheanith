"""Failure tests only (DEC1): a job that breaks on purpose.

FAULT=memhog  keeps allocating memory (MEMHOG_MB, default 400) -> OOMKilled when the limit is lower
FAULT=crash   raises an error right away -> the job fails with exit code 1
"""
import os
import time

LEVEL = "F"
NAME = "fault_" + os.environ.get("FAULT", "crash")
COMPLEXITY = "n/a"


def run():
    kind = os.environ.get("FAULT", "crash")
    if kind == "memhog":
        target = int(os.environ.get("MEMHOG_MB", "400"))
        blocks = []
        for _ in range(target):
            blocks.append(bytearray(1024 * 1024))  # 1 MB, really touched
            time.sleep(0.005)
        return {"allocated_mb": target}
    raise RuntimeError("crash on purpose (failure test)")
