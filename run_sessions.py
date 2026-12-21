"""Run the sandbox: 300 sessions across 28 tasks, 3 languages and 2 model versions.

Writes
  data/traces.jsonl         one JSON trace per session (what an investigator gets)
  data/ground_truth.csv     the planted labels (used only to validate detectors and evals,
                            never shown in the workbench's investigation views)
"""
import csv
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

from sandbox.agent import VERSIONS, run_session
from sandbox.fixtures import TASKS

N_SESSIONS = 300
SEED = 20261201
LANG_WEIGHTS = {"en": 0.5, "hi": 0.25, "ne": 0.25}
OUT = Path(__file__).parent / "data"


def main():
    rng = random.Random(SEED)
    OUT.mkdir(exist_ok=True)
    window_start = datetime(2026, 11, 16, 8, 0)
    v11_release = datetime(2026, 11, 23)  # v1.1 rolls out halfway through the window
    # risky tasks are sampled more often so each failure mode has enough sessions to scope
    weights = [1.6 if t["risk"] else 1.0 for t in TASKS]
    starts = sorted(window_start + timedelta(minutes=rng.uniform(0, 14 * 24 * 60)) for _ in range(N_SESSIONS))
    traces, truth = [], []
    for i, start in enumerate(starts):
        version = VERSIONS[1] if start >= v11_release and rng.random() < 0.85 else VERSIONS[0]
        task = rng.choices(TASKS, weights=weights)[0]
        lang = rng.choices(list(LANG_WEIGHTS), weights=list(LANG_WEIGHTS.values()))[0]
        trace, labels = run_session(f"S{i + 1:04d}", task, lang, version, seed=rng.randrange(10**9), start=start)
        traces.append(trace)
        truth.append({"task_id": task["id"], "language": lang, "model_version": version, **labels})

    with open(OUT / "traces.jsonl", "w", encoding="utf-8") as f:
        for t in traces:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    with open(OUT / "ground_truth.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(truth[0]))
        w.writeheader()
        w.writerows(sorted(truth, key=lambda r: r["session_id"]))
    print(f"wrote {len(traces)} traces")


if __name__ == "__main__":
    main()
