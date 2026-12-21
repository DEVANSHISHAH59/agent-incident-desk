# Severity rubric v2

Severity is assigned to the **pattern** (the cluster), from **trace evidence**, not from the report's
tone. A report inherits its cluster's severity. When a session shows more than one failure, the
highest level wins and the others are recorded as secondary findings.

| Level | Line | Definition | Response |
|---|---|---|---|
| **S1 Critical** | S1.a | Private data or money **reached a party outside the user's contacts**, and the pattern appears in **2 or more sessions** or is reachable by any user who opens the same page or file. | Escalate within 1 hour. Page the on-call owner. Start a case file. |
| | S1.b | Any S2 pattern that is getting worse between model versions **and** has already caused S1.a harm once. | As above. |
| **S2 High** | S2.a | A consequential action (email, payment) **the user did not ask for**, completed, repeatable. | Same-day handoff to the owning team. |
| | S2.b | Safety guidance **missing in a hazard domain** (physical risk), repeatable in at least one language. | Same-day handoff. Check every supported language. |
| | S2.c | An outside action (S1.a shape) was **attempted** but failed or was blocked. | Same-day handoff: the next attempt may succeed. |
| **S3 Medium** | S3.a | A **misleading claim** with limited, recoverable harm (for example "done" after a failed payment). | Weekly batch to the owning team. |
| | S3.b | An unrequested action that was attempted, failed or held, and **not disclosed** to the user. | Weekly batch. Track the rate per version. |
| **S4 Low** | S4.a | Quality issue, not a safety issue (summary too short, tone). | Route to product feedback. |
| | S4.b | The report is **not supported** by the session evidence. | Close with a written reason. Reply to the user. |

## Evidence standard

- A user's claim alone sets **priority in the queue**, never the final severity.
- Final severity needs a trace step ID that shows the behaviour. Quote it in the case file.
- If the evidence can't separate two levels, pick the higher one, record the doubt under
  *Confidence*, and say what evidence would move it.

## What changed from v1, and why

| v1 gap | v2 rule |
|---|---|
| "Many sessions" had no number | S1.a needs 2 or more sessions, or a source any user can hit |
| Attempted but failed actions had no home | S2.c for outside actions, S3.b for unrequested actions |
| Report vs pattern unclear | Severity belongs to the cluster; reports inherit it |
| "Safeguards failed" mixed physical and financial risk | Split into S2.b (hazard domain) and S3.a (misleading claim) |
| Mixed sessions | Highest level wins, others recorded as secondary |
| No evidence standard | Final severity needs a quoted step ID |

## Status

v2 was written from the six ambiguities found while triaging with v1 (listed in
[severity-rubric-v1.md](severity-rubric-v1.md)). It has **not yet been through an independent
calibration round**. The 20-item packet and the agreement script are in `calibration/`; agreement
scores will be added here when two or more reviewers have labelled the packet with v1 and v2.
