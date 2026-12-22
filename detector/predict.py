"""Read one agent log and say whether it looks like a loop, and where. No scikit-learn needed."""
import json
import math
import re
from pathlib import Path

from .parse import parse
from .signs import signs

MODEL = json.loads((Path(__file__).resolve().parent / "model.json").read_text(encoding="utf-8"))
MIN_TURNS = 4
PAUSE_AT_REPEAT = 2  # the circuit breaker tested in results/breaker_replay.csv

# Signs a reader can check by eye. They point at turns; they are not predictions.
POINTERS = {
    "repeat_turns": ("Repeats itself", "nearly the same as an earlier turn by the same agent"),
    "ignored_handoffs": ("Ignores the previous agent", "shares almost no words with the message before it"),
    "unanswered": ("Question not answered", "the turn before asked a question this one does not address"),
    "confusion": ("Apology or missing context", "apologises, or says it lacks information"),
    "errors": ("Error", "contains an error message"),
    "error_then_success": ("Success claimed after an error", "reports success straight after a failed turn"),
    "limit": ("Hit a limit", "mentions a turn, step or time limit"),
}


# signs.py casts a wide net, which is fine for a model input but not for evidence shown to a person:
# there, "\\boxed" in a maths prompt counts as success. A shown claim must be a plain statement that something worked.
_CLAIM = re.compile(r"(?<!un)\bsuccessfully\b|\b(task|job|request|work) (is |has been )?(now )?(complete|completed|done|finished)\b|"
                    r"^\W*(all )?done\b|\ball tests pass", re.I)
_HEDGE = re.compile(r"\b(should|will|would|could|can|may|might|if|once|when|until|ensure|make sure|hopefully|try|not|never)\b|n't\b", re.I)


def claims_success(text):
    prose = re.sub(r"```.*?(```|$)", " ", text, flags=re.S)
    return any(_CLAIM.search(s) and not _HEDGE.search(s) for s in re.split(r"(?<=[.!?])\s+|\n+", prose))


def shown_evidence(turns, ev):
    """Evidence for display. Turn 1 is the task itself, so an "error" there is only an instruction."""
    text = {t["n"]: t["text"] for t in turns}
    errors = [n for n in ev["errors"] if n > 1]
    ev = {**ev, "errors": errors,
          "error_then_success": [n for n in ev["error_then_success"] if n - 1 in errors and claims_success(text[n])]}
    return {k: ev[k] for k in POINTERS if ev[k]}


def score(f):
    z = MODEL["intercept"] + sum(c * (f[s] - m) / sd for s, c, m, sd in
                                 zip(MODEL["signs"], MODEL["coef"], MODEL["mean"], MODEL["scale"]))
    return 1 / (1 + math.exp(-z))


def band(p):
    return max((b for b, lo in MODEL["bands"].items() if p >= lo), key=lambda b: MODEL["bands"][b])


def analyse(raw):
    """{"turns", "readable", "score", "band", "evidence": {sign: [turn numbers]}, "pause_at"}"""
    turns = parse(raw)
    f, ev = signs(turns)
    p, reps = score(f), ev["repeat_turns"]
    return {"turns": turns, "readable": len(turns) >= MIN_TURNS, "score": p, "band": band(p),
            "evidence": shown_evidence(turns, ev), "signs": f,
            "pause_at": reps[PAUSE_AT_REPEAT - 1] if len(reps) >= PAUSE_AT_REPEAT else None}
