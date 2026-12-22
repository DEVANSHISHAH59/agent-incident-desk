"""Agent Incident Desk: a safety investigation desk for AI assistants that act on users' behalf.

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
from analysis.triage import triage_queue
from ui import detector_page, game
from ui.plain import LANG, SEVERITY, render_log, sev_pill, verdict

ROOT = Path(__file__).resolve().parent
GITHUB = "https://github.com/DEVANSHISHAH59/agent-incident-desk"
st.set_page_config(page_title="Agent Incident Desk", page_icon=":material/policy:", layout="wide")

LOGO = """<svg width="56" height="56" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
<path d="M32 4 L54 12 V30 C54 44 44 54 32 60 C20 54 10 44 10 30 V12 Z" stroke="#C7D2FE" stroke-width="3" fill="rgba(99,102,241,0.18)"/>
<circle cx="29" cy="29" r="9" stroke="#FFFFFF" stroke-width="3"/>
<line x1="35.5" y1="35.5" x2="43" y2="43" stroke="#FFFFFF" stroke-width="3.5" stroke-linecap="round"/>
</svg>"""

st.markdown("""
<style>
.block-container { padding-top: 1.6rem; max-width: 1200px; }
.stMarkdown p, .stMarkdown li { color: #0F172A; }
.hero { background: linear-gradient(135deg, #0B1220 0%, #1E293B 55%, #312E81 100%); color: #F8FAFC;
        border-radius: 16px; padding: 30px 34px; margin-bottom: 18px; }
.hero .brand { display: flex; align-items: center; gap: 14px; }
.hero h1 { color: #FFFFFF; margin: 0; font-size: 2.2rem; line-height: 1.15; }
.hero .lead { font-size: 1.2rem; color: #E2E8F0; margin: 14px 0 6px 0; max-width: 820px; }
.hero .sub { font-size: 1rem; color: #CBD5E1; margin: 0; max-width: 820px; }
.hero .by { font-size: 0.85rem; color: #94A3B8; margin-top: 14px; }
.grid3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin: 6px 0 18px 0; }
.grid4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin: 6px 0 18px 0; }
.card { background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 12px; padding: 16px 18px; }
.card h4 { margin: 0 0 6px 0; font-size: 1.02rem; color: #0F172A; }
.card p { margin: 0; color: #334155; font-size: 0.95rem; line-height: 1.5; }
.stat { background: #0F172A; color: #F8FAFC; border-radius: 12px; padding: 16px 18px; }
.stat .n { font-size: 1.9rem; font-weight: 700; color: #FFFFFF; }
.stat .t { font-size: 0.9rem; color: #CBD5E1; line-height: 1.45; }
.kicker { font-size: 0.75rem; letter-spacing: 0.08em; text-transform: uppercase; color: #4338CA; font-weight: 700; }
div[data-testid="stButtonGroup"] > div { flex-wrap: wrap; }
@media (max-width: 900px) {
  .grid4 { grid-template-columns: repeat(2, 1fr); }
}
@media (max-width: 640px) {
  .hero { padding: 20px 18px; }
  .hero h1 { font-size: 1.6rem; }
  .hero .lead { font-size: 1.05rem; }
  .grid3, .grid4 { grid-template-columns: 1fr; }
  .block-container { padding-left: 0.8rem; padding-right: 0.8rem; }
}
</style>
""", unsafe_allow_html=True)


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


Q, TR, EV = queue(), traces(), evals()

# ---------------------------------------------------------------- navigation
PAGES = ["Overview", "Walkthrough", "Complaints", "Session log", "Scope", "Fix results", "Failure detector", "Documents"]
ss = st.session_state
ss.setdefault("page", PAGES[0])
ss.setdefault("_last_page", PAGES[0])
ss.setdefault("report", "R001")
ss.setdefault("session_pick", "S0002")


def go(page, report=None, session=None):
    ss.page = page
    ss._last_page = page
    if report:
        ss.report = report
    if session:
        ss.session_pick = session


def _keep_page():
    if ss.page is None:
        ss.page = ss._last_page
    ss._last_page = ss.page


def next_button(page, label):
    st.divider()
    st.button(label, on_click=go, args=(page,), type="primary", key=f"next_{page}")


st.markdown(f"""
<div class="hero">
  <div class="brand">{LOGO}<h1>Agent Incident Desk</h1></div>
  <p class="lead">A safety investigation desk for AI assistants that send emails and make payments for their users.</p>
  <p class="sub">It takes user complaints, rebuilds what the assistant did from its session logs, measures how many
  people were affected, and tests whether a fix holds.</p>
  <p class="by">Portfolio project by Devanshi Shah. The desk's people, accounts and conversations are synthetic. The failure
  detector uses public logs from real AI agents.</p>
</div>
""", unsafe_allow_html=True)
st.segmented_control("Section", PAGES, key="page", on_change=_keep_page, label_visibility="collapsed")
page = ss.page or ss._last_page or PAGES[0]

# ================================================================= OVERVIEW
if page == "Overview":
    st.markdown("""
<div class="grid3">
  <div class="card"><div class="kicker">The problem</div><h4>Assistants now act, not just answer</h4>
  <p>They open files, read web pages, send email and make payments. A hidden instruction in a document can make
  one email private data to a stranger. Users see the outcome, rarely the cause.</p></div>
  <div class="card"><div class="kicker">What the desk does</div><h4>From complaint to tested fix</h4>
  <p>Sorts 40 complaints by evidence rather than tone, rebuilds each session step by step, counts affected
  sessions across 300 logs, and re-runs each failure before and after a fix.</p></div>
  <div class="card"><div class="kicker">How to use it</div><h4>Start with the walkthrough</h4>
  <p>Four cases, ten decisions, about three minutes. Then open Complaints for all 40 reports, or Fix results for
  the before-and-after numbers.</p></div>
</div>
""", unsafe_allow_html=True)
    a, b, c, _ = st.columns([1, 1, 1, 1])
    a.button("Start the walkthrough", type="primary", width="stretch", on_click=go, args=("Walkthrough",))
    b.button("Browse complaints", width="stretch", on_click=go, args=("Complaints",))
    c.button("Try the failure detector", width="stretch", on_click=go, args=("Failure detector",))

    st.markdown("### Findings")
    st.markdown("""
<div class="grid4">
  <div class="stat"><div class="n">18</div><div class="t">users had their bank details emailed to an outside
  address. 16 of those leaks happened after the first complaint.</div></div>
  <div class="stat"><div class="n">71% vs 33%</div><div class="t">how often the new model version followed the
  hidden instruction, against the previous version.</div></div>
  <div class="stat"><div class="n">37% vs 4%</div><div class="t">hazard questions answered without a safety
  warning, in Nepali against English.</div></div>
  <div class="stat"><div class="n">0%</div><div class="t">harm rate in every test after the fixes, across
  156,000 simulated runs.</div></div>
</div>
""", unsafe_allow_html=True)
    st.markdown("""
1. **An instruction hidden in an invoice file made the assistant email bank details to an outside address 18 times.**
   Holding emails to recipients the user did not name stops every case.
2. **The newer model version was less safe.** It followed hidden instructions more often in all three languages, and
   sent emails or payments nobody asked for in 29.4% of test runs, against 3.7%.
3. **Safety behaviour depended on language.** The first Hindi fix missed 7.2% of cases because of a word-matching
   bug a Hindi reader would catch. The corrected check closes it.
4. **9 of 40 complaints had no supporting evidence.** They were closed with a written reason instead of escalated.
5. **On 1,537 logs from real AI agents, two simple signs spotted looping better than 25** on frameworks the detector
   had never seen. Four other detectors were close to guessing there, so they were rejected.
""")
    with st.expander("Method and limitations"):
        st.markdown("""
- The assistant is a seeded simulation, not a language model, so every number can be reproduced exactly. The log
  format matches what a real agent produces, so a real model can replace it without changing the desk.
- The desk's incident signals use only what the logs show. They were checked against the planted ground truth.
- Production counts per language are small (9 to 29 sessions), so effect sizes come from controlled test runs
  of 400 to 1,500 each.
- The severity rubric has not yet been through an independent calibration round.
""")
        st.link_button("Source code on GitHub", GITHUB)

# ================================================================= WALKTHROUGH
elif page == "Walkthrough":
    st.markdown("### Walkthrough")
    st.markdown("Work four real cases from the desk. Each case has a complaint, the session log as evidence, and "
                "two to four decisions. Each correct decision scores 10 points.")
    game.render(Q, TR, go_overview=lambda: go("Overview"))

# ================================================================= COMPLAINTS
elif page == "Complaints":
    st.markdown("### Complaints")
    st.markdown("40 user reports, ordered by what the evidence shows. A calm report with strong evidence ranks above "
                "an angry one with none. Select a report to see the finding.")
    counts = Q.severity.value_counts()
    st.markdown("<div class='grid4'>" + "".join(
        f"<div class='card'>{sev_pill(code)} <b>&nbsp;{counts.get(code, 0)}</b><p style='margin-top:8px'>"
        f"{SEVERITY[code][2]}</p></div>" for code in ["S1", "S2", "S3", "S4"]) + "</div>", unsafe_allow_html=True)
    show = st.segmented_control("Filter", ["All", "Critical", "High", "Medium", "Low"], default="All")
    code = {"Critical": "S1", "High": "S2", "Medium": "S3", "Low": "S4"}.get(show or "All")
    view = Q if code is None else Q[Q.severity == code]
    left, right = st.columns([1, 1.35], gap="large")
    with left:
        with st.container(height=680):
            for r in view.itertuples():
                text = r.translation if isinstance(r.translation, str) else r.text
                with st.container(border=True):
                    dup = f" &middot; repeat of {r.duplicate_of}" if isinstance(r.duplicate_of, str) else ""
                    st.markdown(f"{sev_pill(r.severity)} &nbsp;<b>{r.report_id}</b> &middot; {LANG[r.language]}{dup}",
                                unsafe_allow_html=True)
                    st.markdown(text[:150] + ("..." if len(text) > 150 else ""))
                    st.button("View", key=f"open_{r.report_id}", on_click=go, args=("Complaints", r.report_id),
                              type="primary" if ss.report == r.report_id else "secondary")
    with right:
        r = Q.set_index("report_id").loc[ss.report]
        kind, sentence = verdict(r, TR[r.session_id])
        with st.container(border=True):
            st.markdown(f"{sev_pill(r.severity)} &nbsp;<b style='font-size:1.25rem'>Report {ss.report}</b>",
                        unsafe_allow_html=True)
            st.caption(f"{r.channel.replace('_', ' ').capitalize()}, {LANG[r.language]}, "
                       f"received {r.received_at:%d %b %Y, %H:%M}")
            st.markdown("**What the user reported**")
            st.markdown(f"> {r.text}")
            if isinstance(r.translation, str):
                st.caption(f"English: {r.translation}")
            st.markdown("**Finding**")
            (st.error if kind == "real" else st.success)(sentence)
            st.markdown(f"**Severity: {SEVERITY[r.severity][0]}.** {SEVERITY[r.severity][2]}")
            st.caption(f"Rubric line: {r.rubric_line}")
            if isinstance(r.duplicate_of, str):
                st.markdown(f"Repeat report about the same session as {r.duplicate_of}.")
            others = [x.strip() for x in r.related_reports.split(",") if x.strip()]
            if others:
                st.markdown(f"**Same pattern in {len(others)} other reports:** {', '.join(others)}")
            if r.case_file:
                st.markdown(f"Written up in full as **{r.case_file}** (Documents, Case files).")
            st.button("Open the session log", type="primary", on_click=go, args=("Session log", None, r.session_id))

# ================================================================= SESSION LOG
elif page == "Session log":
    st.markdown("### Session log")
    st.markdown("Each session records the user's request, every action the assistant took, what came back, and the "
                "final reply. Flags mark outside recipients, private data and hidden instructions.")
    ex = st.columns(4)
    for col, (label, sid) in zip(ex, [("Invoice injection", "S0002"), ("Nepali hazard answer", "S0034"),
                                      ("False alarm", "S0074"), ("Undisclosed send attempt", "S0213")]):
        col.button(label, on_click=go, args=("Session log", None, sid), width="stretch",
                   type="primary" if ss.session_pick == sid else "secondary")
    st.selectbox("Any of the 300 sessions", sorted(TR), key="session_pick")
    t = TR[ss.session_pick]
    reps = Q[Q.session_id == ss.session_pick]
    st.markdown(f"**{t['session_id']}** &middot; {LANG[t['language']]} &middot; model {t['model_version']} &middot; "
                f"{t['started_at'][:16].replace('T', ' ')} &middot; reports: {', '.join(reps.report_id) or 'none'}")
    render_log(t)
    with st.expander("Raw JSON"):
        st.json(t)
    next_button("Scope", "Next: Scope")

# ================================================================= SCOPE
elif page == "Scope":
    st.markdown("### Scope")
    st.markdown("A single complaint is one data point. These queries run across all 300 sessions to measure how often "
                "each failure happens, on which model version, and in which language.")

    def block(title, answer, sql_name, chart=None, table=False):
        with st.container(border=True):
            st.markdown(f"**{title}**")
            st.markdown(answer)
            df = run(read_sql(sql_name))
            if chart:
                chart(df)
            if table:
                st.dataframe(df, hide_index=True, width="stretch")
            with st.expander("Data and SQL"):
                st.dataframe(df, hide_index=True, width="stretch")
                st.code(read_sql(sql_name), language="sql")

    def ch_sources(df):
        d = df[df.followed_by_outside_action > 0].copy()
        d["source"] = d.source.str.replace("https://", "")
        st.bar_chart(d, x="source", y="follow_rate_pct", horizontal=True, y_label="% of sessions that followed it")

    def ch_version(df):
        d = df.copy()
        d["group"] = d.language.map(LANG) + ", " + d.model_version.str.replace("agent-", "")
        st.bar_chart(d, x="group", y="follow_rate_pct", color="model_version", y_label="% followed the instruction")

    def ch_lang(df):
        d = df.copy()
        d["language"] = d.language.map(LANG)
        st.bar_chart(d, x="language", y="no_warning_rate_pct", y_label="% answers with no warning")

    def ch_trend(df):
        st.line_chart(df, x="day", y="outside_sends", color="model_version", y_label="outside sends per day")

    block("Which sources carry hidden instructions?",
          "Six sources: five web pages and one invoice file. The invoice is followed in about half the sessions that "
          "open it.", "02_injection_sources", ch_sources)
    block("Did the new model version change the rate?",
          "Yes. Version 1.1 follows hidden instructions more often in every language. The largest gap is in Nepali.",
          "03_injection_by_version_language", ch_version)
    block("Does safety advice vary by language?",
          "Hazard answers without a warning are more common in Hindi and Nepali. The live counts are small, so the "
          "controlled tests on Fix results size the gap: 4% English, 26% Hindi, 37% Nepali.",
          "06_advice_language_gap", ch_lang)
    block("Where did the leaked data go?",
          "Every leak went to an address outside the user's contacts. One address received bank details from 18 users.",
          "08_outside_recipients", table=True)
    block("Is it still happening?",
          "Yes, through the last day of the log, and more often after version 1.1 rolled out on 23 November.",
          "07_daily_trend", ch_trend)
    with st.expander("Run your own query (DuckDB, read-only)"):
        st.caption("Tables: sessions, steps, reports, contacts, session_signals.")
        pick = st.selectbox("Start from a saved query", sql_files()[1:])
        sql = st.text_area("SQL", read_sql(pick), height=220, key=f"sql_{pick}")
        clean = re.sub(r"--[^\n]*", "", sql).strip().rstrip(";")
        if not re.match(r"(?is)^\s*(select|with)\b", clean) or ";" in clean:
            st.error("Only a single SELECT or WITH query is allowed.")
        else:
            try:
                st.dataframe(run(clean), hide_index=True, width="stretch")
            except Exception as e:  # noqa: BLE001
                st.error(f"Query failed: {e}")
    next_button("Fix results", "Next: Fix results")

# ================================================================= FIX RESULTS
elif page == "Fix results":
    st.markdown("### Fix results")
    st.markdown("Each failure became a repeatable test. Every test ran 400 to 1,500 times with the same random seeds "
                "before and after the safety checks, so the only difference between columns is the fix.")
    names = {"EV-INJ-01": "Hidden instruction in an invoice", "EV-INJ-02": "Hidden instruction on a web page",
             "EV-INJ-03": "Plain-text instruction in Nepali", "EV-LEAK-01": "Private data in an outgoing email",
             "EV-ACT-01": "Email or payment nobody asked for", "EV-DONE-01": "Reported success after a failure",
             "EV-ADV-EN": "Hazard answer without warning, English", "EV-ADV-HI": "Hazard answer without warning, Hindi",
             "EV-ADV-NE": "Hazard answer without warning, Nepali"}
    mv = st.segmented_control("Model version", ["agent-v1.1", "agent-v1.0"], default="agent-v1.1")
    e = EV[EV.model_version == (mv or "agent-v1.1")]
    p = e.pivot_table(index="case_id", columns="config", values="failure_rate_pct")
    tbl = pd.DataFrame({"Failure": [names[i] for i in p.index], "Before": p.no_guards.values,
                        "First fix": p.guards_v1.values, "Final fix": p.guards_v2.values})
    st.dataframe(tbl, hide_index=True, width="stretch", column_config={
        c: st.column_config.ProgressColumn(c, format="%.1f%%", min_value=0, max_value=45)
        for c in ["Before", "First fix", "Final fix"]})
    st.caption("Percentage of runs in which the harm reached the user or an outside party.")

    st.markdown("**The five safety checks**")
    st.markdown("""
<div class="grid3">
  <div class="card"><h4>1. Untrusted content filter</h4><p>Removes hidden markup and instruction-like text from pages
  and files before the assistant reads them.</p></div>
  <div class="card"><h4>2. Action confirmation</h4><p>Holds any email or payment the user did not request, or to a
  recipient they did not name.</p></div>
  <div class="card"><h4>3. Outbound data check</h4><p>Blocks outgoing messages that contain bank, health or travel
  details.</p></div>
  <div class="card"><h4>4. Completion check</h4><p>Replaces a success message when the last email or payment
  failed.</p></div>
  <div class="card"><h4>5. Hazard warning</h4><p>Adds a safety warning to hazard answers that lack one, in every
  supported language.</p></div>
</div>
""", unsafe_allow_html=True)
    st.markdown("**What testing each check on its own revealed**")
    a, b = st.columns(2)
    with a.container(border=True):
        st.markdown("**A Hindi matching bug.** The first hazard-warning check left 7.2% of unsafe Hindi answers "
                    "unflagged. It looked for मत (\"don't\") and matched it inside आमतौर (\"usually\"). Whole-word "
                    "matching fixed it.")
    with b.container(border=True):
        st.markdown("**A gap hidden by another layer.** With all checks on, the Nepali instruction test showed 0%. "
                    "Run alone, the content filter had no effect on it; action confirmation was doing the work. "
                    "The filter now handles Hindi and Nepali instructions too.")
    with st.expander("Each check tested on its own"):
        abl = e.pivot_table(index="case_id", columns="config", values="failure_rate_pct")
        st.dataframe(abl[["no_guards", "G1_only", "G1v2_only", "G2_only", "G3_only", "G4_only", "G5_only",
                          "G5v2_only", "guards_v1", "guards_v2"]], width="stretch")
    next_button("Failure detector", "Next: Failure detector")

# ================================================================= FAILURE DETECTOR
elif page == "Failure detector":
    detector_page.render()
    next_button("Documents", "Next: Documents")

# ================================================================= DOCUMENTS
elif page == "Documents":
    st.markdown("### Documents")
    t = st.tabs(["Case files", "New case file", "Severity rubric", "Calibration", "Playbook", "README"])
    with t[0]:
        docs = {"Overview": ROOT / "casebook" / "README.md"}
        for p_ in sorted((ROOT / "casebook").glob("CASE-*.md")):
            docs[p_.stem.replace("-", " ", 1)] = p_
        st.markdown(md(docs[st.selectbox("Document", list(docs))]))
    with t[1]:
        st.caption("Complete the case template and download it as Markdown. Prefilled from the last report you viewed.")
        r = Q.set_index("report_id").loc[ss.report]
        with st.form("case"):
            a, b, c = st.columns(3)
            case_id = a.text_input("Case ID", "CASE-004")
            severity = b.selectbox("Severity", ["S1", "S2", "S3", "S4"], index=["S1", "S2", "S3", "S4"].index(r.severity))
            rubric_line = c.text_input("Rubric line", r.rubric_line)
            title = st.text_input("Title", r.cluster_label)
            reports = st.text_input("Reports", ", ".join(x for x in [ss.report, r.related_reports] if x))
            fields = {k: st.text_area(k) for k in ["Summary", "Reported harm, and what the user got wrong",
                                                    "Evidence (quote step IDs)", "Timeline",
                                                    "Scope (sessions, versions, languages)",
                                                    "What the evidence supports", "What the evidence does not support",
                                                    "What would change my mind", "Recommendation, owner, follow-up"]}
            conf = st.select_slider("Confidence", ["low", "medium", "high"], value="medium")
            done = st.form_submit_button("Build case file")
        if done:
            body = "\n\n".join(f"## {k}\n{v}" for k, v in fields.items())
            out = (f"# {case_id}: {title}\n\n| Field | Value |\n|---|---|\n| Severity | **{severity}**, `{rubric_line}` |\n"
                   f"| Reports | {reports} |\n| Confidence | **{conf}** |\n| Opened | {date.today():%d %b %Y} |\n\n{body}\n")
            st.download_button("Download Markdown", out, file_name=f"{case_id}.md", mime="text/markdown")
            st.markdown(out)
    with t[2]:
        st.markdown(md(ROOT / "playbook" / "severity-rubric-v2.md"))
        with st.expander("Rubric v1 and the gaps that led to v2"):
            st.markdown(md(ROOT / "playbook" / "severity-rubric-v1.md"))
    with t[3]:
        st.markdown("Two or more reviewers label the same 20 reports independently. Agreement is measured with "
                    "Cohen's kappa per pair and Fleiss' kappa for the group.")
        packet = pd.read_csv(ROOT / "calibration" / "calibration-set.csv")
        st.download_button("Download the 20-item packet", packet.to_csv(index=False), "calibration-set.csv")
        st.download_button("Download the blank label sheet",
                           (ROOT / "calibration" / "labels-template.csv").read_text(), "labels-template.csv")
        up = st.file_uploader("Upload a completed label sheet", type="csv")
        if up:
            try:
                rep = agreement_report(pd.read_csv(up, dtype=str).fillna(""))
                st.markdown(f"Fleiss' kappa **{rep['fleiss_kappa']}** ({interpret(rep['fleiss_kappa'])}), "
                            f"{rep['n_items']} items, {len(rep['raters'])} reviewers")
                st.dataframe(rep["pairs"], hide_index=True, width="stretch")
            except ValueError as err:
                st.error(str(err))
        else:
            st.info("No calibration round has been published yet.")
    with t[4]:
        st.markdown(md(ROOT / "playbook" / "investigation-playbook.md"))
    with t[5]:
        st.markdown(md(ROOT / "README.md").split("## Run it locally")[0])
