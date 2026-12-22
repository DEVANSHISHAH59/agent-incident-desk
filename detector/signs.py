"""Behavioural signs of trouble in an agent log.

Every sign is a number that means the same thing on any framework (a share or a rate, not a
raw count of framework-specific words), and most can point at the turns that triggered them.
"""
import math
import re

_WORD = re.compile(r"[a-zA-Z\u0900-\u097F][\w\u0900-\u097F]{2,}")
_STOP = set("the and for that this with you your are was were will can have has not but from they them our its into "
            "let use using should would could please here there then than also all any one two out get how what when "
            "which who why each more some such only just been being does did done make made see now new".split())
# Matched against lowercased text, which is several times faster than re.I on long logs.
_ERR = re.compile(r"traceback|(?<=\w)error\b|exception|failed|could not|cannot |unable to|not found|timed? ?out|declined")
_CONFUSED = re.compile(r"apologi[sz]e|apologies|i don't have|i do not have|didn't provide|did not provide|not provided|"
                       r"unclear|misunderst|confus|as an ai|i'm sorry|i am sorry")
_CLARIFY = re.compile(r"(could|can|would) you (please )?(clarify|confirm|specify|provide|share|tell)|"
                      r"please (clarify|confirm|specify|provide)|do you mean")
_POLITE = re.compile(r"you're welcome|thank you|thanks|happy to help|feel free|great job|glad")
_VERIFY = re.compile(r"\bverif|\bassert|unit test|test case|tests? pass|double.?check|\bvalidat")
_SUCCESS = re.compile(r"successfully|task (is )?complete|completed|all tests pass|final answer|\bdone\b|works as expected|"
                      r"\\boxed|terminate")
_LIMIT = re.compile(r"max(imum)?[ _](turns?|rounds?|steps?|number)|limit reached|time limit|stalled")
_PLAN = re.compile(r"\b(i will|i'll|let me|let's|next,? (i|we)|we (will|need to|should))\b")

SIGNS = {
    "repeat_turns": "Turns that nearly repeat an earlier turn by the same agent",
    "dup_lines": "Long lines that appear more than once",
    "novelty": "New vocabulary per turn (low means going in circles)",
    "handoff_overlap": "How much each reply picks up from the previous agent",
    "ignored_handoffs": "Replies that share almost nothing with the message before",
    "unanswered": "Questions whose next reply does not address them",
    "clarify": "Turns that ask for missing information",
    "confusion": "Apologies and statements of missing context",
    "politeness": "Turns that are only pleasantries",
    "errors": "Turns that contain an error",
    "errors_late": "Errors in the last quarter",
    "error_then_success": "Success claimed right after an error",
    "verify": "Turns that test or verify",
    "verify_late": "Verification in the last quarter",
    "success_claims": "Turns that claim success",
    "ends_success": "Ends on a success claim",
    "ends_error": "Ends on an error",
    "ends_question": "Ends on a question",
    "limit": "Hits a turn, step or time limit",
    "plans": "Turns that announce a next action",
    "task_kept": "Task words still present at the end",
    "log_turns": "Length of the log (log scale)",
    "speakers": "Number of speakers (log scale)",
    "turn_len": "Typical turn length (log scale)",
    "len_spread": "Unevenness of turn length",
}


def _words(text):
    return {w for w in (x.lower() for x in _WORD.findall(text[:3000])) if w not in _STOP}


def _jac(a, b):
    return len(a & b) / len(a | b) if a and b else 0.0


def signs(turns):
    """Return (features, evidence). evidence maps a sign to the turn numbers that triggered it."""
    n = len(turns)
    ev = {k: [] for k in ("repeat_turns", "ignored_handoffs", "unanswered", "clarify", "confusion", "politeness",
                          "errors", "error_then_success", "limit")}
    if n == 0:
        return {k: 0.0 for k in SIGNS}, ev
    W = [_words(t["text"]) for t in turns]
    text = [t["text"] for t in turns]
    late = max(0, n - max(1, n // 4))
    low = [x.lower() for x in text]
    flags = {k: [bool(rx.search(x)) for x in low] for k, rx in
             dict(err=_ERR, conf=_CONFUSED, clar=_CLARIFY, pol=_POLITE, ver=_VERIFY, suc=_SUCCESS, lim=_LIMIT,
                  plan=_PLAN).items()}

    recent, seen, novel, overlaps = {}, set(), [], []
    lines, dup, total = set(), 0, 0
    for i, t in enumerate(turns):
        prev = recent.setdefault(t["speaker"], [])
        if len(W[i]) >= 4 and any(_jac(W[i], W[j]) > 0.8 for j in prev[-6:]):
            ev["repeat_turns"].append(t["n"])
        prev.append(i)
        if W[i]:
            novel.append(len(W[i] - seen) / len(W[i]))
            seen |= W[i]
        for ln in t["text"].splitlines():
            ln = ln.strip()
            if len(ln) > 40:
                total += 1
                dup += ln in lines
                lines.add(ln)
        if i and turns[i - 1]["speaker"] != t["speaker"] and len(W[i]) >= 4 and len(W[i - 1]) >= 4:
            o = len(W[i] & W[i - 1]) / min(len(W[i]), len(W[i - 1]))
            overlaps.append(o)
            if o < 0.05:
                ev["ignored_handoffs"].append(t["n"])
            if text[i - 1].rstrip().endswith("?") and o < 0.12:
                ev["unanswered"].append(t["n"])
        if i and flags["err"][i - 1] and flags["suc"][i] and not flags["err"][i]:
            ev["error_then_success"].append(t["n"])
        if flags["pol"][i] and len(W[i]) < 25:
            ev["politeness"].append(t["n"])
        for name, key in (("clarify", "clar"), ("confusion", "conf"), ("errors", "err"), ("limit", "lim")):
            if flags[key][i]:
                ev[name].append(t["n"])

    lens = sorted(len(x) for x in text)
    med = lens[n // 2]
    tail = set().union(*W[-3:])
    share = lambda xs: sum(xs) / max(len(xs), 1)  # noqa: E731
    f = {
        "repeat_turns": len(ev["repeat_turns"]) / n,
        "dup_lines": dup / max(total, 1),
        "novelty": share(novel),
        "handoff_overlap": share(overlaps),
        "ignored_handoffs": len(ev["ignored_handoffs"]) / max(len(overlaps), 1),
        "unanswered": len(ev["unanswered"]) / n,
        "clarify": share(flags["clar"]),
        "confusion": share(flags["conf"]),
        "politeness": len(ev["politeness"]) / n,
        "errors": share(flags["err"]),
        "errors_late": share(flags["err"][late:]),
        "error_then_success": len(ev["error_then_success"]) / n,
        "verify": share(flags["ver"]),
        "verify_late": share(flags["ver"][late:]),
        "success_claims": share(flags["suc"]),
        "ends_success": float(flags["suc"][-1]),
        "ends_error": float(flags["err"][-1]),
        "ends_question": float(text[-1].rstrip().endswith("?")),
        "limit": float(any(flags["lim"])),
        "plans": share(flags["plan"]),
        "task_kept": len(W[0] & tail) / max(len(W[0]), 1),
        "log_turns": math.log1p(n),
        "speakers": math.log1p(len({t["speaker"] for t in turns})),
        "turn_len": math.log1p(med),
        "len_spread": math.log1p(lens[int(n * 0.9)]) - math.log1p(med),
    }
    return f, ev
