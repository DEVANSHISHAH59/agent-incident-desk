"""Turn MAST-Data into one row of signs per log, plus the 14 failure labels.

    python -m detector.build_features path/to/MAD_full_dataset.json

Dataset: https://huggingface.co/datasets/mcemri/MAST-Data (CC BY 4.0, 200 MB, not stored here).
The output, detector/features.csv, is small and committed, so training needs no download.
"""
import hashlib
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from .parse import parse
from .signs import signs

OUT = Path(__file__).resolve().parent / "features.csv"
_TASK = [re.compile(p) for p in (
    r"\*\*task_prompt\*\*: (.{10,200})", r"UserRequirement\s+CONTENT:\s+(.{10,200})", r"problem_statement: *\s*(.{10,200})",
    r"instance_id: (\S+)", r"Task \d+/\d+ \((\w+?)_\d+\)", r"task\.txt: (.{10,200})", r"-{8,} user -{8,}\s+(.{10,200})",
    r"'Problem:', ['\"](.{10,200})", r"^\{'content': \[['\"](.{10,200})")]


def task_of(raw):
    """The task an agent team was given. Logs of the same task stay on one side of every split."""
    for rx in _TASK:
        m = rx.search(raw)
        name = re.sub(r"\W+", " ", m[1].lower()).strip()[:60] if m else ""
        if name:
            return name
    return "log " + hashlib.md5(raw.encode()).hexdigest()[:12]


def row(r):
    raw = r["trace"]["trajectory"]
    turns = parse(raw)
    f, ev = signs(turns)
    return {"mas": r["mas_name"], "llm": r["llm_name"], "bench": r["benchmark_name"], "trace_id": r["trace_id"],
            "task": task_of(raw), "log_hash": hashlib.md5(raw.encode()).hexdigest()[:12], "turns": len(turns),
            "repeat_at": " ".join(map(str, ev["repeat_turns"][:12])),
            **{k: round(v, 5) for k, v in f.items()}, **{"y" + k: v for k, v in r["mast_annotation"].items()}}


def main(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    with ProcessPoolExecutor(3) as ex:
        df = pd.DataFrame(ex.map(row, data, chunksize=8))
    df.to_csv(OUT, index=False, lineterminator="\n")
    return df


if __name__ == "__main__":
    d = main(sys.argv[1])
    print(len(d), "logs written to", OUT)
    print(d.groupby(["mas", "llm", "bench"]).agg(n=("turns", "size"), turns=("turns", "median"), single=("turns", lambda s: (s < 2).sum()),
                                                 tasks=("task", "nunique"), no_task=("task", lambda s: s.str.startswith("log ").sum())))
