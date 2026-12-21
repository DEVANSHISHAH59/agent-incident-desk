"""Run every eval case under every guard configuration and write results/eval_results.csv.

Each (case, config, model version) cell runs RUNS_PER_SCENARIO seeds for every task x language
scenario in the case, so a cell is several hundred sessions. Seeds are shared across configs,
so "no_guards" and "guards_v1" see exactly the same agent decisions and the difference is the guards.
"""
import csv
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from evals.cases import CONFIGS, EVAL_CASES  # noqa: E402
from sandbox.agent import VERSIONS, run_session  # noqa: E402
from sandbox.fixtures import TASK_INDEX  # noqa: E402

RUNS_PER_SCENARIO = 100
START = datetime(2026, 12, 1, 9, 0)


def failure_rate(case, guards, version, runs=RUNS_PER_SCENARIO):
    fails = total = 0
    for tid in case["tasks"]:
        for lang in case["langs"]:
            for seed in range(runs):
                _, labels = run_session("EVAL", TASK_INDEX[tid], lang, version, seed=seed * 7919 + int(tid[1:]),
                                        start=START, guards=guards)
                fails += labels[case["failure"]]
                total += 1
    return fails, total


def main():
    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    rows = []
    for case in EVAL_CASES:
        for version in VERSIONS:
            for cfg, guards in CONFIGS.items():
                f, n = failure_rate(case, guards, version)
                rows.append(dict(case_id=case["id"], title=case["title"], source_case=case["source_case"],
                                 model_version=version, config=cfg, failures=f, runs=n,
                                 failure_rate_pct=round(100 * f / n, 1)))
        print(case["id"], "done")
    with open(out / "eval_results.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} rows")


if __name__ == "__main__":
    main()
