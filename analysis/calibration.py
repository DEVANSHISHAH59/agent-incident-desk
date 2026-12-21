"""Inter-rater agreement for severity calibration rounds.

Input: a long or wide table of labels, one column per reviewer, one row per item, values S1-S4.
Cohen's kappa is reported for every reviewer pair (unweighted and linear-weighted, since S1-S4 is
ordinal); Fleiss' kappa for the whole panel.
"""
from itertools import combinations

import pandas as pd

LEVELS = ["S1", "S2", "S3", "S4"]


def cohen_kappa(a, b, weighted=False) -> float:
    a, b = list(a), list(b)
    n = len(a)
    idx = {lvl: i for i, lvl in enumerate(LEVELS)}
    k = len(LEVELS)
    obs = [[0] * k for _ in range(k)]
    for x, y in zip(a, b):
        obs[idx[x]][idx[y]] += 1
    row = [sum(obs[i]) for i in range(k)]
    col = [sum(obs[i][j] for i in range(k)) for j in range(k)]

    def w(i, j):  # disagreement weight
        return abs(i - j) / (k - 1) if weighted else float(i != j)

    po = sum(w(i, j) * obs[i][j] for i in range(k) for j in range(k)) / n
    pe = sum(w(i, j) * row[i] * col[j] for i in range(k) for j in range(k)) / (n * n)
    return 1.0 if pe == 0 else 1 - po / pe


def fleiss_kappa(table: pd.DataFrame) -> float:
    """table: rows = items, columns = reviewers, values = S1-S4."""
    n_items, n_raters = table.shape
    counts = pd.DataFrame([[int((row == lvl).sum()) for lvl in LEVELS] for _, row in table.iterrows()],
                          columns=LEVELS)
    p_j = counts.sum() / (n_items * n_raters)
    p_i = ((counts ** 2).sum(axis=1) - n_raters) / (n_raters * (n_raters - 1))
    p_bar, p_e = p_i.mean(), (p_j ** 2).sum()
    return 1.0 if p_e == 1 else (p_bar - p_e) / (1 - p_e)


def agreement_report(labels: pd.DataFrame, item_col="item_id") -> dict:
    raters = [c for c in labels.columns if c != item_col and not c.startswith("_")]
    table = labels[raters].apply(lambda s: s.str.strip().str.upper())
    bad = ~table.isin(LEVELS)
    if bad.any().any():
        raise ValueError(f"labels must be one of {LEVELS}; found {sorted(set(table[bad].stack()))}")
    pairs = [dict(pair=f"{a} vs {b}", cohen_kappa=round(cohen_kappa(table[a], table[b]), 3),
                  weighted_kappa=round(cohen_kappa(table[a], table[b], weighted=True), 3),
                  raw_agreement=round(float((table[a] == table[b]).mean()), 3))
             for a, b in combinations(raters, 2)]
    disagreements = labels[table.nunique(axis=1) > 1]
    return dict(raters=raters, n_items=len(table), pairs=pd.DataFrame(pairs),
                fleiss_kappa=round(fleiss_kappa(table), 3) if len(raters) >= 2 else None,
                disagreements=disagreements)


def interpret(k: float) -> str:
    """Landis and Koch bands."""
    if k is None:
        return ""
    for cut, word in [(0.8, "almost perfect"), (0.6, "substantial"), (0.4, "moderate"), (0.2, "fair"), (0.0, "slight")]:
        if k > cut:
            return word
    return "poor"
