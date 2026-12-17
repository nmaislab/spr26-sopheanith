"""Rebuild missing .csv files from the saved .json results (DEC1 fix).

    python fix_csv.py

Some competitive L3 runs saved their .json but crashed while writing the .csv
(some pods had no TIMING line). This writes the missing .csv files. Only reads
the .json files; never changes them.
"""
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
made = 0
for js in (HERE / "results").rglob("*.json"):
    if js.parent.name in ("pilot", "failures", "advisor") or not js.name.startswith(("exp", "test")):
        continue
    out = js.with_suffix(".csv")
    if out.exists():
        continue
    try:
        rows = json.loads(js.read_text(encoding="utf-8")).get("jobs", [])
    except (ValueError, OSError):
        continue
    if not rows:
        continue
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    made += 1
    print(f"made {out.relative_to(HERE)}")
print(f"done, {made} csv files made")
