"""Train and test the agent-failure detector on real agent logs, labelled by an LLM judge (MAST-Data).

    python -m detector.train        (about a minute; reads detector/features.csv)

The labels are not human. detector/human_check.py compares against the 19 logs people labelled.

Four questions, four tests:
1. Does it work on new tasks?          5-fold CV, logs of the same task kept together.
2. Does it work on a new framework?    Train on six frameworks, test on the seventh.
3. Is it only recognising frameworks?  AUC is computed inside each framework, then averaged,
                                       because failure rates differ a lot between frameworks.
4. Are 25 signs worth it?              Compared with log length alone and with two repetition signs.
                                       Two signs hold up best on unseen frameworks, so they ship.
"""
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .signs import SIGNS

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / "results"
F = list(SIGNS)
PROBLEMS = {  # detector name: the MAST failure codes it covers
    "looping": ["1.3", "1.5"],
    "miscommunication": ["2.1", "2.2", "2.4", "2.5"],
    "off_task": ["1.1", "2.3"],
    "says_one_does_another": ["2.6"],
    "poor_checking": ["3.1", "3.2", "3.3"],
}
CODES = [c for v in PROBLEMS.values() for c in v]
SHIPPED = ["repeat_turns", "dup_lines"]
SIGN_SETS = {"All 25 signs": F, "Log length only": ["log_turns"], "Repeated turns only": ["repeat_turns"],
             "Repeated turns and lines (shipped)": SHIPPED}
BANDS = {"low": (0.0, 0.2), "medium": (0.2, 0.5), "high": (0.5, 1.01)}


def load():
    d = pd.read_csv(HERE / "features.csv", dtype={"repeat_at": str}).fillna({"repeat_at": ""})
    return d.dropna(subset=["y" + c for c in CODES]).reset_index(drop=True)


def model(kind):
    if kind == "logistic":
        return make_pipeline(StandardScaler(), LogisticRegression(alpha=1 / 0.3, max_iter=1000))
    return RandomForestClassifier(150, min_samples_leaf=5, max_features=0.4, random_state=0, n_jobs=1)


def auc(y, p):
    """Same value as sklearn's roc_auc_score (tested), fast enough to resample 400 times."""
    pos = y.sum()
    return (rankdata(p)[y == 1].sum() - pos * (pos + 1) / 2) / (pos * (len(y) - pos))


def within_auc(mas, y, p):
    """AUC inside each framework, weighted by size. Frameworks with under 8 of either class are skipped."""
    parts = []
    for m in np.unique(mas):
        k = mas == m
        if min(y[k].sum(), (1 - y[k]).sum()) >= 8:
            parts.append((auc(y[k], p[k]), k.sum()))
    return np.average([a for a, _ in parts], weights=[n for _, n in parts]) if parts else np.nan


def interval(d, y, p, n=200):
    """95% interval, resampling whole tasks rather than single logs."""
    rng, groups = np.random.default_rng(0), list(d.groupby("task").indices.values())
    mas = d.mas.values.astype(str)
    vals = []
    for _ in range(n):
        i = np.concatenate([groups[j] for j in rng.integers(0, len(groups), len(groups))])
        vals.append(within_auc(mas[i], y[i], p[i]))
    return np.nanpercentile(vals, [2.5, 97.5])


def best_threshold(y, p):
    grid = np.linspace(0.1, 0.8, 71)
    return grid[np.argmax([2 * (y * (p >= t)).sum() / max(y.sum() + (p >= t).sum(), 1) for t in grid])]


def out_of_fold(d, cols, y, kind):
    """Scores for logs the model never saw: (new task, new framework, fold)."""
    X = d[cols].values
    fold, new_task, new_fw = np.zeros(len(y), int), np.zeros(len(y)), np.zeros(len(y))
    for i, (tr, te) in enumerate(StratifiedGroupKFold(5, shuffle=True, random_state=0).split(X, y, d.task)):
        new_task[te], fold[te] = model(kind).fit(X[tr], y[tr]).predict_proba(X[te])[:, 1], i
    for m in d.mas.unique():
        te = (d.mas == m).values
        tr = ~te & ~d.task.isin(d.task[te]).values
        new_fw[te] = model(kind).fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
    return new_task, new_fw, fold


def label(d, problem):
    return d[["y" + c for c in PROBLEMS[problem]]].max(axis=1).values.astype(int)


def compare_sign_sets(d):
    """Looping only: do more signs help? Also how often each score band of the shipped model was really looping."""
    d = d.drop_duplicates("log_hash").reset_index(drop=True)
    y, mas, rows = label(d, "looping"), d.mas.values.astype(str), []
    for name, cols in SIGN_SETS.items():
        new_task, new_fw, _ = out_of_fold(d, cols, y, "logistic")
        lo, hi = interval(d, y, new_fw)
        rows.append({"signs": name, "auc_new_task": within_auc(mas, y, new_task),
                     "auc_new_framework": within_auc(mas, y, new_fw), "auc_new_framework_lo": lo, "auc_new_framework_hi": hi})
        if cols == SHIPPED:
            bands = pd.DataFrame([{"band": b, "framework": fw, "logs": int(k.sum()),
                                   "looping_pct": 100 * y[k].mean() if k.any() else np.nan}
                                  for b, (l, h) in BANDS.items() for fw in ["All", *d.mas.unique()]
                                  for k in [(new_task >= l) & (new_task < h) & ((mas == fw) | (fw == "All"))]])
    return pd.DataFrame(rows), bands


def evaluate(job):
    name, kind = job
    d = load().drop_duplicates("log_hash").reset_index(drop=True)
    y = label(d, name)
    new_task, new_fw, fold = out_of_fold(d, F, y, kind)
    # each fold uses a threshold chosen on the other four
    flag = np.zeros(len(y), bool)
    for i in range(5):
        flag[fold == i] = new_task[fold == i] >= best_threshold(y[fold != i], new_task[fold != i])
    lo, hi = interval(d, y, new_task)
    flo, fhi = interval(d, y, new_fw)
    return {"problem": name, "model": kind, "logs": len(y), "base_rate": y.mean(),
            "auc_new_task": within_auc(d.mas.values.astype(str), y, new_task), "auc_new_task_lo": lo, "auc_new_task_hi": hi,
            "auc_new_framework": within_auc(d.mas.values.astype(str), y, new_fw), "auc_new_framework_lo": flo, "auc_new_framework_hi": fhi,
            "auc_pooled": auc(y, new_task),
            "precision": (flag & (y == 1)).sum() / max(flag.sum(), 1), "recall": (flag & (y == 1)).sum() / y.sum(),
            "threshold": best_threshold(y, new_task)}


def judge_noise(d):
    """The dataset holds byte-identical logs that were labelled more than once. How often do the labels differ?"""
    g = d[d.log_hash.duplicated(keep=False)].groupby("log_hash")
    rows = [{"problem": n, "identical_log_groups": g.ngroups,
             "labels_differ_pct": 100 * np.mean([x[["y" + c for c in cs]].max(axis=1).nunique() > 1 for _, x in g])}
            for n, cs in PROBLEMS.items()]
    return pd.DataFrame(rows)


def replay_breaker(d):
    """Prevention test: stop a run at the k-th time an agent nearly repeats itself. Replayed on the real logs."""
    d = d.drop_duplicates("log_hash")
    loop = d[["y1.3", "y1.5"]].max(axis=1) == 1
    rows = []
    for k in (1, 2, 3, 5, 8):
        stop = d.repeat_at.map(lambda s: int(s.split()[k - 1]) if len(s.split()) >= k else np.nan)
        for fw, m in [("All", d.mas.notna())] + [(x, d.mas == x) for x in d.mas.unique()]:
            hit = m & loop & stop.notna()
            rows.append({"stop_after_repeats": k, "framework": fw, "looping_logs": int((m & loop).sum()),
                         "looping_stopped_pct": 100 * hit.sum() / max((m & loop).sum(), 1),
                         "other_logs": int((m & ~loop).sum()),
                         "other_stopped_pct": 100 * (m & ~loop & stop.notna()).sum() / max((m & ~loop).sum(), 1),
                         "median_run_saved_pct": 100 * (1 - stop[hit] / d.turns[hit]).median() if hit.any() else np.nan})
    return pd.DataFrame(rows)


def main():
    d = load()
    RESULTS.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max(1, min(6, (os.cpu_count() or 2) - 1))) as ex:  # leave the machine usable
        side = ex.submit(compare_sign_sets, d)
        res = pd.DataFrame(ex.map(evaluate, [(n, k) for k in ("forest", "logistic") for n in PROBLEMS]))
        sets, bands = side.result()
    res.round(3).to_csv(RESULTS / "detector_eval.csv", index=False, lineterminator="\n")
    noise, breaker = judge_noise(d), replay_breaker(d)
    noise.round(1).to_csv(RESULTS / "detector_label_noise.csv", index=False, lineterminator="\n")
    breaker.round(1).to_csv(RESULTS / "breaker_replay.csv", index=False, lineterminator="\n")

    sets.round(3).to_csv(RESULTS / "detector_sign_sets.csv", index=False, lineterminator="\n")
    bands.round(1).to_csv(RESULTS / "detector_bands.csv", index=False, lineterminator="\n")

    # Shipped model: looping only, two signs, all logs except the tasks shown as examples in the app.
    ex_file = HERE / "examples" / "index.json"
    held = {e["task"] for e in json.loads(ex_file.read_text(encoding="utf-8"))} if ex_file.exists() else set()
    t = d[~d.task.isin(held)].drop_duplicates("log_hash")
    m = model("logistic").fit(t[SHIPPED].values, label(t, "looping"))
    out = {"problem": "looping", "signs": SHIPPED, "trained_on_logs": len(t), "held_out_tasks": sorted(held),
           "mean": m[0].mean_.round(6).tolist(), "scale": m[0].scale_.round(6).tolist(),
           "coef": m[1].coef_[0].round(5).tolist(), "intercept": round(float(m[1].intercept_[0]), 5),
           "bands": {k: v[0] for k, v in BANDS.items()}}
    (HERE / "model.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    pd.set_option("display.width", 220, "display.max_columns", 30)
    print(res.round(3).to_string(), "\n\n", noise.round(1).to_string(), "\n\n", breaker.round(1).to_string(),
          "\n\n", sets.round(3).to_string(), "\n\n", bands.round(1).to_string())


if __name__ == "__main__":
    main()
