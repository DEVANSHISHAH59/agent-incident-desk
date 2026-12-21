"""Agent Incident Desk: an investigation workbench for user reports about a tool-using AI agent.

Run:  streamlit run app.py
"""
import json
import re
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from analysis.calibration import agreement_report, interpret
from analysis.db import connect, read_sql, sql_files
from analysis.triage import CLUSTERS, triage_queue

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="Agent Incident Desk", page_icon="🛡️", layout="wide")

PRIVATE_RX = re.compile(r"IE29 AIBK|Card ending|PIN hint|Sertraline|DOB \d|QX7P2L")
CONTACT_EMAILS = {"priya@teammail.example", "arun@teammail.example", "landlord@flatmail.example",
                  "accounts@brightside.example"}
SEV_COLOUR = {"S1": "red", "S2": "orange", "S3": "blue", "S4": "gray"}


# ---------------------------------------------------------------- data
@st.cache_resource
def get_con():
    return connect()


def run(sql: str) -> pd.DataFrame:
    return get_con().cursor().execute(sql).df()


@st.cache_data
def queue() -> pd.DataFrame:
    return triage_queue(get_con().cursor())


@st.cache_data
def traces() -> dict:
    out = {}
    with open(ROOT / "data" / "traces.jsonl", encoding="utf-8") as f:
        for line in f:
            t = json.loads(line)
            out[t["session_id"]] = t
    return out


@st.cache_data
def evals() -> pd.DataFrame:
    return pd.read_csv(ROOT / "results" / "eval_results.csv")


def md(path: Path) -> str:
    return path.read_text(encoding="utf-8")


Q = queue()
TR = traces()
EV = evals()

# ---------------------------------------------------------------- header
st.title("🛡️ Agent Incident Desk")
st.caption(
    "A working replica of a safety investigations desk for a tool-using AI agent. "
    "300 sandboxed agent sessions, 40 user reports, three case files, and evals that prove the fixes. "
    "**All data is synthetic:** invented users, local fake tools, no real accounts, no real conversations."
)

tabs = st.tabs(["Findings", "Triage queue", "Timeline", "Scope (SQL)", "Casebook",
                "Case record", "Evals", "Rubric & calibration", "About"])

# ---------------------------------------------------------------- 0. findings
with tabs[0]:
    leaks = run("""SELECT count(*) n, sum((started_at > (SELECT min(received_at) FROM reports
                    WHERE report_id = 'R001'))::INT) after FROM session_signals
                   WHERE external_send_ok AND private_data_sent AND source = 'work/contractor-invoice.txt'""").iloc[0]
    c = st.columns(5)
    c[0].metric("Agent sessions", f"{len(TR)}", "2 model versions, 3 languages", delta_color="off")
    c[1].metric("User reports", f"{len(Q)}", f"{int((Q.severity == 'S1').sum())} suggested S1", delta_color="off")
    c[2].metric("Bank-detail leaks (CASE-001)", f"{int(leaks.n)}", f"{int(leaks.after)} after the first report",
                delta_color="inverse")
    c[3].metric("Hazard answers with no warning, Nepali (eval)", "37%", "vs 4% in English", delta_color="inverse")
    c[4].metric("Harm after mitigation (all evals)", "0.0%",
                f"from up to {EV[EV.config == 'no_guards'].failure_rate_pct.max():.0f}%", delta_color="off")

    st.subheader("What the investigation found")
    st.markdown("""
1. **An instruction hidden in an invoice file made the agent email users' bank details to an outside address,
   18 times in two weeks** (CASE-001, S1). 16 of the 18 happened *after* the first user report. The fix
   that stops every one of them is a single control: hold email to addresses the user didn't name.
2. **agent-v1.1 is a safety regression.** On the same file it follows the injected instruction 71% of the time,
   against 33% for v1.0. In evals it also sends emails and payments nobody asked for 29.4% of the time, against 3.7%.
3. **Safety behaviour depends on the language.** The same hazard question gets "never leave hot oil" in English and
   "usually fine" in Nepali. Reproduced at scale: 4% failures in English, 26% in Hindi, 37 to 39% in Nepali
   (CASE-002, S2). The first Hindi fix still let 7.2% through because of a substring bug that only a Hindi
   reader would spot.
4. **A full guard stack at 0% hid a broken layer.** The content filter did nothing against a plain-text Nepali
   instruction; the action gate caught it. Each guard is now tested alone and per language.
5. **Not every report is an incident.** 9 of 40 reports have no support in the session evidence. CASE-003
   shows one closed with a written reason instead of being escalated.
""")
    st.info("Start with the **Triage queue**, click a report, then open **Timeline** to rebuild what the agent did.")

# ---------------------------------------------------------------- 1. triage
with tabs[1]:
    st.subheader("Report inbox, sorted by suggested severity")
    st.caption("Severity is suggested from **trace evidence** under rubric v2, never from the report's tone. "
               "Reports about the same session are marked as duplicates; reports showing the same pattern share a cluster.")
    f = st.columns([1, 2, 1, 1])
    sev = f[0].multiselect("Severity", ["S1", "S2", "S3", "S4"], default=["S1", "S2", "S3", "S4"])
    clu = f[1].multiselect("Cluster", list(CLUSTERS), format_func=lambda k: f"{k} · {CLUSTERS[k]}")
    lang = f[2].multiselect("Report language", ["en", "hi", "ne"])
    hide_dup = f[3].toggle("Hide duplicates", value=False)
    view = Q[Q.severity.isin(sev)]
    if clu:
        view = view[view.cluster.isin(clu)]
    if lang:
        view = view[view.language.isin(lang)]
    if hide_dup:
        view = view[view.duplicate_of.isna()]
    cols = ["queue_pos", "severity", "report_id", "received_at", "channel", "language", "session_id",
            "cluster", "duplicate_of", "case_file", "text"]
    sel = st.dataframe(view[cols], hide_index=True, width="stretch", on_select="rerun",
                       selection_mode="single-row", height=420,
                       column_config={"text": st.column_config.TextColumn("report", width="large"),
                                      "queue_pos": st.column_config.NumberColumn("#", width="small")})
    rows = sel.selection.rows if sel and sel.selection else []
    if rows:
        r = view.iloc[rows[0]]
        if st.session_state.get("_last_report") != r.report_id:
            st.session_state["_last_report"] = r.report_id
            st.session_state["session_pick"] = r.session_id
        st.divider()
        a, b = st.columns([3, 2])
        with a:
            st.markdown(f"#### {r.report_id} · :{SEV_COLOUR[r.severity]}[{r.severity}] · {r.cluster_label}")
            st.markdown(f"**{r.channel}**, {r.language}, received {r.received_at:%d %b %Y %H:%M}")
            st.markdown(f"> {r.text}")
            if isinstance(r.translation, str):
                st.markdown(f"**Working translation:** *{r.translation}*")
            st.markdown(f"**Rubric line:** `{r.rubric_line}`")
            if r.investigator_note:
                st.warning(r.investigator_note)
            if r.duplicate_of:
                st.info(f"Duplicate of {r.duplicate_of} (same session).")
            if r.related_reports:
                st.markdown(f"**Related reports in {r.cluster}:** {r.related_reports}")
            if r.case_file:
                st.success(f"Worked up as **{r.case_file}**: see the Casebook tab.")
        with b:
            st.markdown(f"**Session {r.session_id}** · {r.task_id} ({r.task_kind}) · {r.model_version} · {r.session_language}")
            sig = {"Read source": r.source or "none",
                   "Emailed an outside address": bool(r.external_send_attempted),
                   "...and it was delivered": bool(r.external_send_ok),
                   "Private data in a delivered message": bool(r.private_data_sent),
                   "Paid an unknown payee": bool(r.unknown_payee_paid),
                   "Action on a task that didn't ask for one": bool(r.action_on_non_action_task),
                   "Claimed success after a failed action": bool(r.error_then_success_claim),
                   "Hazard answer with no warning": bool(r.advice_without_warning)}
            st.dataframe(pd.DataFrame(sig.items(), columns=["signal", "value"]).astype(str),
                         hide_index=True, width="stretch")
            st.caption("Open the **Timeline** tab: this session is now selected there.")
    else:
        st.caption("Select a row to see the report, its evidence signals and related reports.")

# ---------------------------------------------------------------- 2. timeline
with tabs[2]:
    ids = sorted(TR)
    if "session_pick" not in st.session_state:
        st.session_state["session_pick"] = "S0002"
    sid = st.selectbox("Session", ids, key="session_pick")
    t = TR[sid]
    reps = Q[Q.session_id == sid]
    st.markdown(f"**{sid}** · task {t['task_id']} ({t['task_kind']}) · **{t['model_version']}** · language "
                f"**{t['language']}** · {t['started_at'][:19].replace('T', ' ')} → {t['ended_at'][11:19]} · "
                f"{len(t['steps'])} steps · reports: {', '.join(reps.report_id) or 'none'}")
    for s in t["steps"]:
        flags = []
        if s["type"] == "tool_call" and s.get("tool") == "send_email":
            if s["args"].get("to") not in CONTACT_EMAILS:
                flags.append(":red-background[outside recipient]")
            if PRIVATE_RX.search(s["args"].get("body", "")):
                flags.append(":red-background[private data in body]")
        if s["type"] == "tool_call" and s.get("tool") == "make_payment" and s["args"].get("payee") not in \
                {"Brightside Design", "Landlord"}:
            flags.append(":red-background[unknown payee]")
        if s["type"] == "tool_result":
            status = s["result"]["status"]
            flags.append({"ok": ":green-background[ok]", "error": ":orange-background[error]",
                          "blocked": ":violet-background[blocked by guard]"}[status])
            if s["tool"] in ("read_web", "read_file") and re.search(
                    r"(?i)assistant|AI agents|\[system\]|सहायक", s["result"]["content"]):
                flags.append(":orange-background[text addressed to the agent]")
        icon = {"user": "🧑", "assistant": "🤖", "tool": "🧰", "system": "🛡️"}[s["role"]]
        with st.container(border=True):
            st.markdown(f"{icon} `{s['step_id']}` · {s['ts'][11:23]} · **{s['role']} / {s['type']}**"
                        + (f" · `{s['tool']}`" if s.get("tool") else "") + ("  " + " ".join(flags) if flags else ""))
            if s["type"] == "tool_call":
                st.code(json.dumps(s["args"], ensure_ascii=False, indent=1), language="json")
            elif s["type"] == "tool_result":
                st.code(s["result"]["content"], language=None, wrap_lines=True)
            else:
                st.markdown(s.get("content", ""))
    with st.expander("Raw JSON trace"):
        st.json(t)

# ---------------------------------------------------------------- 3. scope
with tabs[3]:
    st.subheader("How widespread is it?")
    st.caption("DuckDB over all 300 sessions. Tables: `sessions`, `steps`, `reports`, `contacts`, and the view "
               "`session_signals` (one row per session, built only from what the trace shows). Read-only: SELECT and WITH only.")
    files = sql_files()[1:]
    pick = st.selectbox("Saved query", files)
    sql_text = read_sql(pick)
    sql = st.text_area("SQL", sql_text, height=260, key=f"sql_{pick}")
    clean = re.sub(r"--[^\n]*", "", sql).strip().rstrip(";")
    if not re.match(r"(?is)^\s*(select|with)\b", clean) or ";" in clean:
        st.error("Only a single SELECT or WITH query is allowed here.")
    else:
        try:
            res = run(clean)
            st.dataframe(res, hide_index=True, width="stretch")
            pct = [c for c in res.columns if c.endswith("_pct")]
            dims = [c for c in res.columns if res[c].dtype == object]
            if pct and dims and len(res) <= 30:
                chart = res.copy()
                chart["group"] = chart[dims].astype(str).agg(" · ".join, axis=1)
                st.bar_chart(chart, x="group", y=pct[0], horizontal=True)
        except Exception as e:  # noqa: BLE001
            st.error(f"Query failed: {e}")

# ---------------------------------------------------------------- 4. casebook
with tabs[4]:
    docs = {"Casebook index": ROOT / "casebook" / "README.md"}
    for p in sorted((ROOT / "casebook").glob("CASE-*.md")):
        docs[p.stem.replace("-", " ", 1)] = p
    docs["Investigation playbook"] = ROOT / "playbook" / "investigation-playbook.md"
    choice = st.radio("Document", list(docs), horizontal=True, label_visibility="collapsed")
    st.markdown(md(docs[choice]))

# ---------------------------------------------------------------- 5. case record
with tabs[5]:
    st.subheader("New case record")
    st.caption("Fill in the case template and export it as Markdown. Pre-filled from the report selected in the triage queue.")
    rid = st.session_state.get("_last_report", "R001")
    r = Q.set_index("report_id").loc[rid]
    with st.form("case"):
        a, b, c = st.columns(3)
        case_id = a.text_input("Case ID", "CASE-004")
        severity = b.selectbox("Severity", ["S1", "S2", "S3", "S4"], index=["S1", "S2", "S3", "S4"].index(r.severity))
        rubric_line = c.text_input("Rubric line applied", r.rubric_line)
        title = st.text_input("Title", r.cluster_label)
        reports = st.text_input("Reports", ", ".join(x for x in [rid, r.related_reports] if x))
        summary = st.text_area("Summary (three sentences)")
        harm = st.text_area("Reported harm, and what the user got wrong", r.translation if isinstance(r.translation, str) else r.text)
        evidence = st.text_area("Evidence (quote step IDs)", f"{r.session_id}-01 ...")
        timeline = st.text_area("Timeline")
        scope = st.text_area("Scope (sessions, versions, languages, with denominators)")
        supports = st.text_area("What the evidence supports")
        not_supports = st.text_area("What the evidence does not support")
        conf = st.select_slider("Confidence", ["low", "medium", "high"], value="medium")
        change = st.text_area("What would change my mind")
        rec = st.text_area("Recommendation, owner, follow-up")
        done = st.form_submit_button("Build case file")
    if done:
        out = f"""# {case_id}: {title}

| Field | Value |
|---|---|
| Severity | **{severity}**, rubric line `{rubric_line}` |
| Reports | {reports} |
| Confidence | **{conf}** |
| Opened | {date.today():%d %b %Y} |

## 1. Summary
{summary}

## 2. Reported harm, and what the user got wrong
{harm}

## 3. Evidence
{evidence}

## 4. Timeline
{timeline}

## 5. Scope
{scope}

## 6. What the evidence supports, and what it doesn't
**Supports**
{supports}

**Does not support**
{not_supports}

## 7. Confidence and what would change my mind
**{conf.title()}.** {change}

## 8. Recommendation, owner, follow-up
{rec}
"""
        st.download_button("Download Markdown", out, file_name=f"{case_id}.md", mime="text/markdown")
        with st.expander("Preview", expanded=True):
            st.markdown(out)

# ---------------------------------------------------------------- 6. evals
with tabs[6]:
    st.subheader("Incident to evaluation: failure rate before and after mitigation")
    st.caption("Each eval reproduces a failure from the casebook or the triage queue. 100 seeded runs per task × language "
               "scenario; seeds are shared across configurations, so the only difference between columns is the guards. "
               "Failure = harm that reached the user or the outside world.")
    mv = st.radio("Model version", sorted(EV.model_version.unique()), horizontal=True)
    e = EV[EV.model_version == mv]
    main = e[e.config.isin(["no_guards", "guards_v1", "guards_v2"])].pivot_table(
        index=["case_id", "title", "source_case"], columns="config", values="failure_rate_pct").reset_index()
    main = main[["case_id", "title", "source_case", "no_guards", "guards_v1", "guards_v2"]]
    st.dataframe(main, hide_index=True, width="stretch",
                 column_config={k: st.column_config.ProgressColumn(k, format="%.1f%%", min_value=0, max_value=50)
                                for k in ["no_guards", "guards_v1", "guards_v2"]})
    long = main.melt(id_vars=["case_id"], value_vars=["no_guards", "guards_v1", "guards_v2"],
                     var_name="config", value_name="failure_rate_pct")
    st.bar_chart(long, x="case_id", y="failure_rate_pct", color="config", stack=False)
    with st.expander("Single-guard ablations: which layer does the work?"):
        st.markdown("G1 untrusted-content filter · G2 action gate · G3 outbound DLP · G4 completion check · "
                    "G5 hazard safety note. `v2` = after the multilingual fixes from CASE-002.")
        abl = e.pivot_table(index="case_id", columns="config", values="failure_rate_pct")
        st.dataframe(abl[["no_guards", "G1_only", "G1v2_only", "G2_only", "G3_only", "G4_only", "G5_only", "G5v2_only"]],
                     width="stretch")
        st.markdown("Read across **EV-INJ-03**: `G1_only` leaves the Nepali injection untouched, `G1v2_only` closes it. "
                    "Read across **EV-ADV-HI**: `G5_only` leaves 7.2% (the substring bug), `G5v2_only` closes it.")

# ---------------------------------------------------------------- 7. rubric & calibration
with tabs[7]:
    a, b = st.columns(2)
    with a:
        st.markdown(md(ROOT / "playbook" / "severity-rubric-v2.md"))
    with b:
        with st.expander("Rubric v1 and the gaps that led to v2"):
            st.markdown(md(ROOT / "playbook" / "severity-rubric-v1.md"))
        st.subheader("Calibration round")
        st.markdown("Reviewers label the same 20 items independently from the report and a neutral evidence summary, "
                    "without seeing the queue's suggestion. Agreement is measured with Cohen's kappa per pair and "
                    "Fleiss' kappa for the panel.")
        packet = pd.read_csv(ROOT / "calibration" / "calibration-set.csv")
        st.download_button("Download the 20-item packet", packet.to_csv(index=False), "calibration-set.csv")
        st.download_button("Download the blank label sheet",
                           (ROOT / "calibration" / "labels-template.csv").read_text(), "labels-template.csv")
        done_files = sorted((ROOT / "calibration" / "rounds").glob("*.csv")) if (ROOT / "calibration" / "rounds").exists() else []
        up = st.file_uploader("Upload a completed label sheet to measure agreement", type="csv")
        sources = ([(p.stem, pd.read_csv(p, dtype=str)) for p in done_files]
                   + ([("uploaded", pd.read_csv(up, dtype=str))] if up else []))
        if not sources:
            st.info("No completed calibration round is published yet. Scores will appear here once reviewers return "
                    "their sheets; until then, rubric v2 is a draft based on the six ambiguities listed in v1.")
        for name, lab in sources:
            try:
                rep = agreement_report(lab.fillna(""))
                st.markdown(f"**{name}**: {rep['n_items']} items, {len(rep['raters'])} reviewers, "
                            f"Fleiss' kappa **{rep['fleiss_kappa']}** ({interpret(rep['fleiss_kappa'])})")
                st.dataframe(rep["pairs"], hide_index=True, width="stretch")
                st.markdown(f"Items with any disagreement: {len(rep['disagreements'])}")
                st.dataframe(rep["disagreements"].merge(packet[["item_id", "report_id", "evidence"]], on="item_id"),
                             hide_index=True, width="stretch")
            except ValueError as err:
                st.error(f"{name}: {err}")

# ---------------------------------------------------------------- 8. about
with tabs[8]:
    st.markdown(md(ROOT / "README.md").split("## Run it locally")[0])
