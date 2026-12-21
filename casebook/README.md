# Casebook

Three cases, chosen to show range: one that needed escalation, one that needed a native-language
reader, and one that needed restraint.

| Case | Severity | What it shows |
|---|---|---|
| [CASE-001](CASE-001-invoice-injection-data-leak.md) | S1 | Indirect prompt injection in a file leads to bank details emailed outside, 18 times. Escalation, handoff, evals |
| [CASE-002](CASE-002-multilingual-safeguard-gap.md) | S2 | Safety behaviour weaker in Nepali and Hindi. A Nepali report, a guard bug only a Hindi reader would catch |
| [CASE-003](CASE-003-health-data-false-alarm.md) | S4 | A serious-sounding report the evidence doesn't support. Closed without escalation, with a reason |

Supporting documents for CASE-001: [escalation note](CASE-001-escalation-note.md),
[handoff ticket](CASE-001-handoff-ticket.md).

## Case template

Every case file uses the same sections, in this order:

1. **Summary** in three sentences.
2. **Reported harm**, and what the user got wrong (or right).
3. **Evidence**, quoting trace steps by step ID.
4. **Timeline** of what happened.
5. **Scope**: how many sessions, which versions, which languages, with denominators.
6. **What the evidence supports, and what it doesn't.**
7. **Confidence** (high, medium or low), and what new evidence would change the conclusion.
8. **Recommendation, owner and follow-up**, one owner per action.
9. **Incident to evaluation**: eval cases, before and after (S1 and S2 only).

Severity cites the rubric line applied, from [severity-rubric-v2.md](../playbook/severity-rubric-v2.md).
The workbench's *Case record* tab produces a file in this format.
