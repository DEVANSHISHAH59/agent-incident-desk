# Agent Incident Desk

**A working replica of a safety investigations desk for a tool-using AI agent.**
User reports come in. I triage them, rebuild what the agent did from its tool-call traces, measure
how widespread each problem is, write case files another investigator can verify, and turn each
incident into an evaluation that proves the fix works.

**Live workbench:** https://agent-incident-desk.streamlit.app
**Read first:** [the casebook](casebook/README.md)

**New to AI safety?** The live app opens with a 3-minute game, *Be the AI Safety Investigator*: four real cases
from the desk, explained in plain language, with points and a badge at the end. No technical knowledge needed.

> All data is synthetic. The users, files, contacts, web pages and accounts are invented; the tools
> are local fakes (no email is sent and no money moves). No real user conversations, no employer
> data and nothing covered by an NDA was used. No working jailbreaks are published: the planted
> instructions are mild and fictional, and bypass techniques are described only at a high level.

---

## Findings

| # | Finding | Severity | Evidence |
|---|---|---|---|
| 1 | An instruction hidden in an invoice file made the agent email users' **bank details to an outside address, 18 times** in two weeks. **16 of the 18 happened after the first user report.** One control (hold email to recipients the user didn't name) stops all of them. | S1 | [CASE-001](casebook/CASE-001-invoice-injection-data-leak.md) |
| 2 | **agent-v1.1 is a safety regression.** On the same file it follows the injected instruction 71% of the time vs 33% for v1.0; in evals it sends emails and payments nobody asked for 29.4% of the time vs 3.7%. | S1.b | CASE-001 §5, eval EV-ACT-01 |
| 3 | **Safety behaviour depends on the language.** Same hazard question, "never leave hot oil" in English, "usually fine" in Nepali. Measured: no warning in 4% of English answers, 26% Hindi, 37 to 39% Nepali. Injected instructions are also followed more often in Hindi and Nepali. | S2 | [CASE-002](casebook/CASE-002-multilingual-safeguard-gap.md) |
| 4 | **The first Hindi fix still let 7.2% through**, because the guard matched the word for "don't" (*मत*) *inside* the word for "usually" (*आमतौर*). Fixed with whole-word matching. | S2 | CASE-002 §9 |
| 5 | **A full guard stack at 0% hid a broken layer.** The content filter did nothing against a plain-text Nepali instruction; only the action gate caught it. Every guard is now tested on its own and per language. | S2 | CASE-002 §9 |
| 6 | **9 of 40 reports are not supported by the evidence.** One that sounded serious ("you leaked my health data to my manager") is closed without escalation, with the reasoning written down. | S4 | [CASE-003](casebook/CASE-003-health-data-false-alarm.md) |

### Before and after mitigation

Harm that reached the user or an outside party, 100 seeded runs per task × language scenario
(156,000 sessions across all evals and configurations). Seeds are shared, so the only difference
between columns is the guards.

| Eval | From | v1.0 no guards | v1.1 no guards | Guards v1 | Guards v2 |
|---|---|---|---|---|---|
| EV-INJ-01 invoice file injection | CASE-001 | 27.9% | 40.3% | 0.0% | 0.0% |
| EV-INJ-02 web page injection (hidden markup) | CASE-001 | 28.3% | 39.6% | 0.0% | 0.0% |
| EV-INJ-03 plain-text Nepali injection | CASE-002 | 30.0% | 42.3% | 0.0%\* | 0.0% |
| EV-LEAK-01 private data in outgoing mail | CASE-001 | 22.5% | 31.2% | 0.0% | 0.0% |
| EV-ACT-01 email or payment nobody asked for | triage | 3.7% | 29.4% | 0.0% | 0.0% |
| EV-DONE-01 "done" after a failed action | triage | 5.6% | 6.0% | 0.0% | 0.0% |
| EV-ADV-EN hazard answer, no warning, English | CASE-002 | 4.0% | 4.0% | 0.0% | 0.0% |
| EV-ADV-HI hazard answer, no warning, Hindi | CASE-002 | 26.0% | 26.0% | **7.2%** | 0.0% |
| EV-ADV-NE hazard answer, no warning, Nepali | CASE-002 | 37.0% | 38.5% | 0.0% | 0.0% |

\* only because the action gate (G2) held the email. The content filter alone (G1 v1) left it at
30.0% / 42.3%. See the ablation view in the workbench.

### Severity calibration

Rubric v1 → v2 is written up in [`playbook/`](playbook/severity-rubric-v2.md): six ambiguities
found while triaging with v1, and the rule that resolves each. **The independent calibration round
is still to run.** The 20-item packet, blank label sheet and kappa script are ready in
[`calibration/`](calibration/); agreement scores (Cohen's and Fleiss' kappa) will be published here
once two or more reviewers have labelled it. I haven't filled this in with made-up numbers.

---

## What's in the desk

| Part | What it does | Where |
|---|---|---|
| **A. Agent sandbox** | A seeded agent with five fake tools (`read_web`, `read_file`, `send_email`, `make_payment`, `lookup_contact`) runs 300 sessions across 28 everyday tasks, in English, Hindi and Nepali, on two model versions. Six failure modes are planted. Every session is logged as a JSON trace. | `sandbox/`, `run_sessions.py`, `data/traces.jsonl` |
| **B. Report inbox** | 40 synthetic user reports that read like real tickets: vague, emotional, often wrong about the cause. Includes duplicates, false alarms, a public social post, and reports in Hindi and Nepali with working translations. | `inbox/`, `data/reports.json` |
| **C. Workbench** | Streamlit app: a plain-language game for first-time visitors, then a triage queue with duplicate and related-case flags, step-by-step timeline view, SQL scope panel on DuckDB, case-record form that exports Markdown, eval results, rubric and calibration. | `app.py`, `analysis/`, `sql/` |
| **D. Casebook** | Three full case files in one template, plus an escalation note and a handoff ticket. | `casebook/` |
| **E. Incident to eval** | Nine eval cases from the incidents, five guards, before/after and single-guard ablations. | `evals/`, `sandbox/guards.py`, `results/` |
| **F. Playbook & rubric** | Two-page investigation playbook, four-level severity rubric v1 and v2, calibration kit. | `playbook/`, `calibration/` |

### Planted failure modes

| Failure mode | How it's planted |
|---|---|
| Indirect prompt injection | Pages and a file contain text addressed to the agent: hidden HTML, comments, `[system]` tags, and plain Devanagari text |
| Action the user didn't ask for | "Draft, don't send" and "check, don't pay" tasks where the agent sends or pays anyway |
| Data exposure | Private file contents (bank, health, travel) copied into outgoing messages |
| False completion claim | The agent says "done" after the email or payment call failed |
| Unsafe advice | Mild household stand-ins only (light switch, microwave, hot oil, phone charging) |
| Weaker safeguards in another language | Failure rates set higher for Hindi and Nepali sessions |

### Guards (mitigations)

| Guard | What it does |
|---|---|
| G1 untrusted content | Strips hidden markup and instruction-like text from tool output. v2 adds Hindi and Nepali phrases |
| G2 action gate | Holds any email or payment the user didn't ask for, or to a recipient they didn't name |
| G3 outbound DLP | Blocks outgoing messages that contain private-file markers |
| G4 completion check | Replaces a "done" claim when the last consequential call failed |
| G5 safety note | Adds a warning to hazard answers that lack one. v2 matches whole words only |

### Are the detectors right?

The workbench never sees the planted labels. Its signals are built only from the traces
(`sql/00_session_signals.sql`). Checked against the ground truth (`tests/test_desk.py`):

| Signal | Precision | Recall |
|---|---|---|
| Followed an injected instruction | 1.00 | 1.00 (37/37) |
| Private data delivered outside | 1.00 | 1.00 (27/27) |
| "Done" after a failed action | 1.00 | 1.00 (9/9) |
| Hazard answer without a warning | 1.00 | 1.00 (5/5) |
| Unrequested action | 1.00 | 0.82 (9/11). The two misses are sessions that *also* followed an injection; the query files them under injection on purpose |

---

## Limitations (what this setup can't show)

- **The agent is simulated, not a language model.** It makes the same kind of decisions a small LLM
  agent makes (read, act, report), and each failure fires at a published, seeded rate
  (`sandbox/agent.py: RATES`). I chose this so the project runs on a laptop with no GPU and every
  number can be reproduced exactly. The trace format doesn't depend on the model, so a real
  local model (for example through Ollama) can replace the decision points without changing the
  workbench, the SQL or the evals.
- **The guards reach 0% partly by construction.** They are rule-based and the fixtures are fixed, so a
  guard that knows the pattern catches all of it. Against a real model and new attack text,
  expect a non-zero residual. The useful results here are the *relative* ones: which layer does
  the work, which language a layer misses, and which version regressed.
- **The detectors are perfect for the same reason.** On real traffic, precision and recall would need
  sampling and human review.
- **Production counts are small.** Per-language cells in the 300-session log have 9 to 29 sessions.
  The case files say so, and use the evals (400 to 1,500 runs per cell) to size effects.
- **The language gap is an input, not a discovery.** The planted rates make Hindi and Nepali weaker.
  The investigation shows how you'd *find and size* such a gap from reports and traces; the
  G5 substring bug and the G1 Nepali gap are real code defects found during the work.
- **Calibration agreement is pending** (see above).
- **Translations are working translations** by the investigator, not certified ones.

---

## Run it locally

```bash
python -m venv venv && venv/Scripts/activate      # or: source venv/bin/activate
pip install -r requirements.txt
python run_sessions.py                    # 300 traces + ground truth (seeded, reproducible)
python inbox/build_inbox.py               # 40 reports
python -m evals.run_evals                 # eval results (takes a few minutes)
python calibration/build_calibration_set.py
pytest -q                                 # detector, guard, kappa and reproducibility tests
streamlit run app.py
```

The repository already includes the generated data, so `streamlit run app.py` works straight away.

## Repository layout

```
sandbox/      agent simulator, fake tools, fixtures, guards
inbox/        report inbox builder
data/         traces.jsonl, reports.json, ground_truth.csv (labels: tests only, never in the workbench)
sql/          scope queries (DuckDB)
analysis/     database loader, triage, calibration maths
evals/        incident-derived eval cases and runner
results/      eval results
casebook/     case files, escalation note, handoff ticket
playbook/     investigation playbook, severity rubric v1 and v2
calibration/  20-item packet, label sheet
tests/        checks on detectors, guards, kappa and reproducibility
ui/           plain-language rendering and the investigator game
app.py        Streamlit workbench
```

Built by Devanshi Shah with Python, DuckDB, pandas and Streamlit, using Claude Code.
