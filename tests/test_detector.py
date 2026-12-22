"""Checks on the failure detector: parsing, signs, the shipped model and the claims made about it."""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from detector.parse import parse  # noqa: E402
from detector.predict import MODEL, POINTERS, analyse, band, claims_success  # noqa: E402
from ui.detector_page import PLACEHOLDER, PREVENTION, draft_note  # noqa: E402

EX = ROOT / "detector" / "examples"
INDEX = json.loads((EX / "index.json").read_text(encoding="utf-8"))
LOOP = "\n".join(f"{who}: {text}" for _ in range(4) for who, text in [
    ("Planner", "Please open the quarterly report file and send me the totals"),
    ("Worker", "Error: could not open the quarterly report file, permission denied")])


def example(kind):
    return analyse((EX / f"{kind}.json").read_text(encoding="utf-8"))


def test_plain_transcript_loop_is_found_at_the_right_turns():
    r = analyse(LOOP)
    assert [t["speaker"] for t in r["turns"][:2]] == ["Planner", "Worker"]
    assert r["evidence"]["repeat_turns"] == [3, 4, 5, 6, 7, 8]
    assert r["pause_at"] == 4 and r["band"] == "high"


def test_placeholder_on_the_page_works_if_pasted():
    assert analyse(PLACEHOLDER)["evidence"]["repeat_turns"] == [3, 4]


def test_json_messages_give_the_same_result_as_text():
    msgs = [{"role": s, "content": t} for s, t in (ln.split(": ", 1) for ln in LOOP.splitlines())]
    assert analyse(json.dumps(msgs))["score"] == pytest.approx(analyse(LOOP)["score"])


def test_success_after_error_is_pointed_out():
    r = analyse("User: Send the invoice to Arun\nAgent: Trying to send now\nTool: Error: message failed\n"
                "Agent: The invoice was sent successfully")
    assert r["evidence"]["error_then_success"] == [4]


@pytest.mark.parametrize("text,claim", [
    ("The invoice was sent successfully.", True), ("Done. I've emailed Arun.", True), ("The task is complete.", True),
    ("I apologize for the error. This version should run successfully.", False), ("Put the answer in \\boxed{}.", False),
    ("The file was not saved successfully.", False), ("It ran unsuccessfully.", False),
    ("```python\nprint('completed successfully')\n```", False)])
def test_only_plain_statements_count_as_a_success_claim(text, claim):
    assert claims_success(text) == claim


def test_repeated_apologies_are_not_shown_as_success_claims():
    ev = example("hit")["evidence"]
    assert "error_then_success" not in ev and 1 not in ev["errors"]


@pytest.mark.parametrize("raw", ["", "hello", "{", "[]", "[1, 2]", "{'content': [", "\x00\x01", "Planner: hi"])
def test_odd_input_is_reported_as_unreadable_not_a_crash(raw):
    assert not analyse(raw)["readable"]


def test_answer_key_is_removed_before_scoring():
    text = " ".join(t["text"] for t in parse("Planner: solve it\nanswer: 42\nWorker: working on it"))
    assert "42" not in text


@pytest.mark.parametrize("kind,expected", [("hit", "high"), ("clean", "low"), ("false_alarm", "high"), ("miss", "low")])
def test_examples_behave_as_the_page_describes(kind, expected):
    r = example(kind)
    assert r["readable"] and r["band"] == expected
    judged = next(e for e in INDEX if e["kind"] == kind)["judge_says_looping"]
    assert judged == (kind in ("hit", "miss"))


def test_example_tasks_were_held_out_of_training():
    assert {e["task"] for e in INDEX} == set(MODEL["held_out_tasks"])


def test_pure_python_score_matches_scikit_learn():
    pytest.importorskip("sklearn")
    from detector.train import SHIPPED, label, load, model
    d = load()
    t = d[~d.task.isin(MODEL["held_out_tasks"])].drop_duplicates("log_hash")
    m = model("logistic").fit(t[SHIPPED].values, label(t, "looping"))
    for kind in ("hit", "clean", "false_alarm", "miss"):
        r = example(kind)
        want = m.predict_proba([[r["signs"][s] for s in SHIPPED]])[0, 1]
        assert r["score"] == pytest.approx(want, abs=1e-3)


def test_page_claims_match_the_results():
    s = pd.read_csv(ROOT / "results" / "detector_sign_sets.csv").set_index("signs").auc_new_framework
    assert s.idxmax() == "Repeated turns and lines (shipped)"
    b = pd.read_csv(ROOT / "results" / "breaker_replay.csv").query("stop_after_repeats == 2").set_index("framework")
    assert (b.loc[["MetaGPT", "Magentic", "AG2"], "other_stopped_pct"] < 6).all()
    assert b.loc["ChatDev", "other_stopped_pct"] > 50


def test_every_sign_has_a_prevention_step_and_the_note_states_limits():
    assert set(POINTERS) == set(PREVENTION)
    note = draft_note(example("hit"), "test")
    assert "## Not established" in note and "needs human review" in note
    assert band(0.0) == "low" and band(1.0) == "high"
