#!/usr/bin/env python3
"""
Rebuilds the benchmark summary from one or more benchmark_raw.csv files.
Incomplete runs (stopped with Ctrl+C) are skipped automatically.

Usage:
  python3 summarize.py results/benchmark_raw.csv results_llm/benchmark_raw.csv
Output: results_final/benchmark_summary.md and .json
"""
import csv
import json
import os
import sys
from collections import defaultdict

import run_benchmark as rb


def main(paths, out="results_final"):
    rows = []
    for path in paths:
        with open(path, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                for key in ("run", "action_ok", "exact_ok"):
                    r[key] = int(r[key])
                r["client_ms"] = float(r["client_ms"])
                r.setdefault("llm_call_errors", "")  # column added in v5
                r["_file"] = path
                rows.append(r)
    n_tests = len({r["id"] for r in rows})
    groups = defaultdict(list)
    for r in rows:
        groups[(r["_file"], r["mode"], r["run"])].append(r)
    kept, per_mode_runs = [], defaultdict(int)
    for (path, mode, run), rr in sorted(groups.items()):
        if len(rr) < n_tests:
            print(f"skipping incomplete run: {mode} run {run} in {path} ({len(rr)}/{n_tests})")
            continue
        per_mode_runs[mode] += 1
        for r in rr:  # renumber runs per mode across files
            r["run"] = per_mode_runs[mode]
        kept += rr
    modes = [m for m in ("rules", "hybrid", "llm_qwen", "llm_qwen7", "llm_llama") if per_mode_runs.get(m)]
    summary = rb.summarise(kept, modes, max(per_mode_runs.values()))
    summary["runs_per_mode"] = dict(per_mode_runs)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "benchmark_summary.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)
    text = rb.markdown(summary) + f"\nRuns per mode: {dict(per_mode_runs)}\n"
    with open(os.path.join(out, "benchmark_summary.md"), "w", encoding="utf-8") as fh:
        fh.write(text)
    print(text)
    print(f"Saved in {out}/")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
