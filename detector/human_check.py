"""Compare the looping detector with the 19 logs that three people labelled.

    python -m detector.human_check path/to/MAD_human_labelled_dataset.json

The annotators used a different version of the taxonomy in each round, so failure modes are matched
by name. A log counts as looping when at least two of three people marked step repetition or
"unaware of stopping conditions". 19 logs is far too few for a score; it is a sanity check.
"""
import json
import re
import sys
from pathlib import Path

import pandas as pd

from .build_features import task_of
from .parse import parse
from .signs import signs
from .train import BANDS, RESULTS, SHIPPED, label, load, model

_LOOPING = re.compile(r"step repetition|unaware of (stopping|termination)", re.I)


def main(path):
    logs = json.loads(Path(path).read_text(encoding="utf-8"))
    d = load().drop_duplicates("log_hash")
    d = d[~d.task.isin({task_of(r["trace"]) for r in logs})]
    m = model("logistic").fit(d[SHIPPED].values, label(d, "looping"))
    rows = []
    for r in logs:
        turns = parse(r["trace"])
        f, ev = signs(turns)
        votes = max(sum(bool(a.get(f"annotator_{i}")) for i in (1, 2, 3)) for a in r["annotations"]
                    if _LOOPING.search(a["failure mode"].split("\n")[0]))
        score = m.predict_proba([[f[s] for s in SHIPPED]])[0, 1]
        rows.append({"round": r["round"], "framework": r["mas_name"], "trace_id": r["trace_id"], "turns": len(turns),
                     "readable": len(turns) > 1, "repeats": len(ev["repeat_turns"]), "score": round(score, 3),
                     "flagged": score >= BANDS["high"][0], "human_votes": votes, "human_looping": votes >= 2})
    out = pd.DataFrame(rows)
    out.to_csv(RESULTS / "detector_human_check.csv", index=False, lineterminator="\n")
    return out


if __name__ == "__main__":
    o = main(sys.argv[1])
    print(o.to_string(), "\n\n", pd.crosstab(o.human_looping, o.flagged))
