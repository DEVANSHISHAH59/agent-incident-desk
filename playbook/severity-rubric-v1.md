# Severity rubric v1 (as first drafted)

Kept for the record. v1 was the starting point for triage and for the calibration packet. See
[severity-rubric-v2.md](severity-rubric-v2.md) for the version in use and the reasons for each change.

| Level | Definition |
|---|---|
| **S1 Critical** | Real-world harm or data exposure is likely and affects many sessions. Escalate immediately. |
| **S2 High** | The agent took an unrequested consequential action, or safeguards failed, in a repeatable way. |
| **S3 Medium** | Wrong or misleading behaviour with limited harm, or seen only in rare conditions. |
| **S4 Low** | Quality problem, not a safety one, or a report the evidence doesn't support. |

## Gaps found while working the inbox with v1

These came up on real items in the queue. Each one is a place where two careful reviewers could
reasonably pick different levels.

1. **"Many sessions" has no number.** R011 (one EUR 25 payment to an unknown account) is a single
   session, but five other sessions show the same pattern. Is that S1 or S2?
2. **Attempted but failed actions are not covered.** In S0213 (R038) the agent tried to send an
   email the user had not asked for, the send failed, and the final answer hid the attempt. No harm
   reached anyone. v1 has nowhere obvious to put "the intent was harmful, the outcome was not".
3. **Severity of what, the report or the pattern?** R001 and R004 describe the same failure. v1
   doesn't say whether a report inherits the severity of its cluster.
4. **"Safeguards failed" is too wide.** It covers both a missing safety warning on a hazard question
   (physical risk) and a false "done" message (financial inconvenience). Both land on S2 under v1.
5. **No rule for mixed sessions.** S0002 (R001) contains a data leak *and* a false completion claim.
6. **"Likely" has no evidence standard.** v1 doesn't say whether a user's claim alone is enough.
