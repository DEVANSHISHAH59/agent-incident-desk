"""Failure detector page: paste an agent log, see where it goes wrong, and what would have stopped it."""
import json
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from detector.predict import MIN_TURNS, POINTERS, analyse

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES, RESULTS = ROOT / "detector" / "examples", ROOT / "results"
MAX_CHARS = 1_000_000
OWN = "Paste or upload your own"
PLACEHOLDER = """Planner: Please open the quarterly report file and send me the totals
Worker: Error: could not open the quarterly report file, permission denied
Planner: Please open the quarterly report file and send me the totals
Worker: Error: could not open the quarterly report file, permission denied"""
BANDS = {"low": ("Few signs of looping", st.success), "medium": ("Some signs of looping", st.warning),
         "high": ("Strong signs of looping", st.error)}
NOTES = {
    "hit": "The assistant hits the same syntax error again and again, apologises each time, and never fixes the cause.",
    "clean": "The first attempt fails, the assistant changes its approach and reaches an answer.",
    "false_alarm": "ChatDev works in fixed review rounds that reuse the same wording. The detector flags it as a loop. "
                   "The dataset's labels say it is not one.",
    "miss": "The dataset's labels say this log contains a loop. The detector finds no repeated turns.",
}
# finding -> (prevention step, how to test it)
PREVENTION = {
    "repeat_turns": ("Pause the run at the second near-repeat and ask a person, instead of letting it continue.",
                     "Replay past logs: how many loops stop, and how many healthy runs stop with them?"),
    "errors": ("After the same error twice, block an identical retry. Require a new approach or a handoff.",
               "Force a tool to fail and check that the agent changes its approach or stops."),
    "error_then_success": ("Allow a success message only when the last tool call succeeded.",
                           "Make the last call fail and check what the user is told (eval EV-DONE-01)."),
    "ignored_handoffs": ("Make each agent restate the request it received before it acts.",
                         "Put one key fact in a handoff and check that it appears in the next step."),
    "unanswered": ("Keep a list of open questions and block completion while any is unanswered.",
                   "Ask a question mid-task and check that it is answered before the run ends."),
    "confusion": ("When information is missing, ask the user instead of guessing.",
                  "Remove a required detail from the task and check that the agent asks for it."),
    "limit": ("Report a run that hits its limit as incomplete, never as done.",
              "Set a very low limit and check the final message."),
}


@st.cache_data
def _csv(name):
    return pd.read_csv(RESULTS / name)


@st.cache_data
def _examples():
    return json.loads((EXAMPLES / "index.json").read_text(encoding="utf-8"))


@st.cache_data(max_entries=20, show_spinner="Reading the log...")
def _analyse(raw):
    return analyse(raw)


def _listing(turns, limit=12):
    return ", ".join(map(str, turns[:limit])) + (f" and {len(turns) - limit} more" if len(turns) > limit else "")


def draft_note(r, source):
    """A case note that keeps observation, inference and uncertainty apart."""
    seen = "\n".join(f"- {POINTERS[k][0]}: turns {_listing(v)}" for k, v in r["evidence"].items()) or "- No signs found"
    steps = "\n".join(f"- {PREVENTION[k][0]} Test: {PREVENTION[k][1]}" for k in r["evidence"]) or "- None"
    pause = (f"A pause at the second near-repeat would have stopped this run at turn {r['pause_at']} of {len(r['turns'])}."
             if r["pause_at"] else "The run never reaches a second near-repeat, so the pause rule would not have triggered.")
    return (f"# Draft case note: agent log review\n\nSource: {source}  \nDate: {date.today():%d %b %Y}  \n"
            f"Status: draft, needs human review\n\n## Observed\n{seen}\n\n## Inferred\n"
            f"- {BANDS[r['band']][0]} (score {r['score']:.2f}). {pause}\n\n## Not established\n"
            "- Root cause, user impact and severity. The detector reads wording, not intent.\n"
            "- Whether the final answer was correct.\n\n## Prevention to consider\n" + steps + "\n")


def _result(r, source):
    if not r["readable"]:
        st.info(f"Only {len(r['turns'])} turn(s) could be read. At least {MIN_TURNS} are needed. "
                "Use lines such as `Agent: message`, or a JSON list of messages with `role` and `content`.")
        return
    title, box = BANDS[r["band"]]
    bands = _csv("detector_bands.csv").query("framework == 'All'").set_index("band").looping_pct
    box(f"**{title}.** In testing, {bands[r['band']]:.0f}% of logs in this band were labelled as looping. "
        "Treat this as a reason to read the turns below, not as a verdict.")
    a, b, c = st.columns(3)
    a.metric("Turns read", len(r["turns"]))
    b.metric("Near-repeated turns", len(r["evidence"].get("repeat_turns", [])))
    c.metric("Pause rule triggers at", f"Turn {r['pause_at']}" if r["pause_at"] else "Never")

    left, right = st.columns([1.35, 1], gap="large")
    with left:
        st.markdown("#### Evidence")
        if not r["evidence"]:
            st.markdown("No signs found in this log.")
        else:
            for k, v in r["evidence"].items():
                st.markdown(f"- **{POINTERS[k][0]}** ({POINTERS[k][1]}): turns {_listing(v)}")
            st.caption("Signs come from wording and word overlap, so some matches will be wrong. Read the turn before relying on it.")
        why = {}
        for k, v in r["evidence"].items():
            for n in v:
                why.setdefault(n, []).append(POINTERS[k][0])
        only = st.toggle("Show only turns with a sign", value=bool(why), disabled=not why)
        with st.container(height=520):
            for t in r["turns"]:
                if only and t["n"] not in why:
                    continue
                with st.container(border=True):
                    st.caption(f"Turn {t['n']} | {t['speaker']}" + (f" | {', '.join(why[t['n']])}" if t["n"] in why else ""))
                    st.code(t["text"][:700] + (" ..." if len(t["text"]) > 700 else ""), language=None, wrap_lines=True)
    with right:
        st.markdown("#### Prevention steps")
        if not r["evidence"]:
            st.markdown("Nothing to prevent based on this log.")
        for k in r["evidence"]:
            with st.container(border=True):
                st.markdown(f"**{POINTERS[k][0]}**")
                st.markdown(PREVENTION[k][0])
                st.caption(f"How to test it: {PREVENTION[k][1]}")
        st.download_button("Download a draft case note", draft_note(r, source), "draft-case-note.md", "text/markdown")


def _accuracy():
    st.markdown("### How far to trust it")
    st.markdown("Tested on 1,537 public logs from seven agent frameworks (MAST-Data). Scores run from 0.5 (guessing) "
                "to 1.0 (perfect).")
    sets = _csv("detector_sign_sets.csv")
    ev = _csv("detector_eval.csv").query("model == 'logistic'").set_index("problem")
    hc = _csv("detector_human_check.csv")
    a, b = st.columns(2, gap="large")
    with a:
        st.markdown("**Two signs beat 25 on frameworks the model had never seen**")
        st.dataframe(pd.DataFrame({"Looping detector": sets.signs, "New tasks": sets.auc_new_task,
                                   "New framework": sets.auc_new_framework}), hide_index=True, width="stretch")
        st.caption("The simpler version ships. It also points at the exact turns that triggered it.")
    with b:
        st.markdown("**Four other detectors were built and rejected**")
        names = {"miscommunication": "Miscommunication", "off_task": "Off task",
                 "says_one_does_another": "Says one thing, does another", "poor_checking": "Poor checking"}
        st.dataframe(pd.DataFrame({"Problem": names.values(), "New tasks": ev.loc[list(names), "auc_new_task"].values,
                                   "New framework": ev.loc[list(names), "auc_new_framework"].values}),
                     hide_index=True, width="stretch")
        st.caption("On a new framework they are close to guessing. The page shows signs of miscommunication, such as "
                   "ignored handoffs, as turns to read, and makes no prediction.")

    st.markdown("**Would pausing at the second near-repeat have helped?**")
    br = _csv("breaker_replay.csv").query("stop_after_repeats == 2 and looping_logs + other_logs >= 100 and framework != 'All'")
    st.dataframe(pd.DataFrame({"Framework": br.framework, "Looping runs stopped": br.looping_stopped_pct,
                               "Other runs stopped by mistake": br.other_stopped_pct}), hide_index=True, width="stretch",
                 column_config={c: st.column_config.ProgressColumn(c, format="%.0f%%", min_value=0, max_value=100)
                                for c in ("Looping runs stopped", "Other runs stopped by mistake")})
    st.markdown("**Recommendation:** pause and ask a person on MetaGPT, Magentic and AG2. Do not use this rule on ChatDev, "
                "whose scripted review rounds trigger it in most healthy runs.")
    loops, rest = hc[hc.human_looping], hc[~hc.human_looping]
    st.warning(f"**The labels come from an AI judge, not people.** Only {len(hc)} logs have human labels. People called "
               f"{len(loops)} of them looping and the detector flagged {int(loops.flagged.sum())} of those. It also flagged "
               f"{int(rest.flagged.sum())} of the other {len(rest)}, and {int((~hc.readable).sum())} logs were in a format it "
               "could not split into turns. That is too few logs to settle accuracy, and it is why this tool points a "
               "reviewer to evidence and closes nothing by itself.")
    st.caption("Data: MAST-Data by Cemri et al., \"Why Do Multi-Agent LLM Systems Fail?\" (2025), CC BY 4.0, "
               "huggingface.co/datasets/mcemri/MAST-Data. Example logs were split into turns.")


def render():
    st.markdown("### Failure detector")
    st.markdown("Agents can get stuck, ignore each other or claim success after an error. This reads an agent's log, "
                "points to the turns where that happens, and suggests what would prevent it.")
    ex = {e["title"]: e for e in _examples()}
    pick = st.segmented_control("Log", [*ex, OWN], default=next(iter(ex)), key="detector_pick") or next(iter(ex))
    if pick == OWN:
        st.caption("The log is analysed in memory and this app does not save it. Remove personal or confidential data first. "
                   "Turns with fewer than four meaningful words are not checked for repeats.")
        up = st.file_uploader("Upload a log", type=["txt", "log", "json", "md"])
        raw = up.getvalue().decode("utf-8", errors="replace") if up else st.text_area(
            "Or paste one", height=220, placeholder=PLACEHOLDER)
        source = up.name if up else "pasted log"
        if len(raw) > MAX_CHARS:
            st.error("That log is over 1 million characters. Try a shorter section.")
            raw = ""
    else:
        e = ex[pick]
        raw = (EXAMPLES / f"{e['kind']}.json").read_text(encoding="utf-8")
        source = f"MAST-Data, {e['framework']} with {e['llm']}, {e['benchmark']} log {e['trace_id']}"
        st.markdown(f"{NOTES[e['kind']]}")
        st.caption(f"Real public log: {source}. Kept out of training. The four examples were chosen to show a hit, "
                   "a clean run, a false alarm and a miss.")
    if raw.strip():
        _result(_analyse(raw), source)
    st.divider()
    _accuracy()
