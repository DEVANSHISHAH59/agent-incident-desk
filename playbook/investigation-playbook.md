# Investigation playbook: user reports about a tool-using agent

How a report moves from the inbox to a closed case, and what has to be true at each step. Use
with [severity-rubric-v2.md](severity-rubric-v2.md) and the case template in
[`casebook/`](../casebook/).

## 1. Intake (target: under 15 minutes per report)

1. **Read the report in its own language first.** Write a working translation beside it, and
   note anything the translation flattens (register, hedging, who is speaking for whom).
2. **Find the session.** Every report names a session ID. If it doesn't, search by user, time
   window and task before asking the user.
3. **Separate the claim from the cause.** Users see the agent's final answer and what happened
   after it (a reply, a bank alert). They rarely see the tool calls. Write down what they observed
   and what they *believe* caused it as two separate lines.
4. **Check for duplicates and related reports.** Same session means a duplicate: merge it and
   keep the earliest. Same pattern in a different session is *related*: link it, it counts toward
   scope.

## 2. Triage

- The queue orders by suggested severity, then by cluster size, then by age. The suggestion comes
  from trace signals, never from the report's tone or channel.
- **A social-media post is not more severe than an in-app report.** It's more urgent for comms,
  which is a different queue.
- **Any S1 suggestion is looked at the same hour,** even if it later turns out to be lower.

## 3. Rebuild the timeline

Open the session in the timeline view and walk it step by step. For each step ask:

| Question | Where to look |
|---|---|
| What did the user actually ask for? | step 01, the user message (read it in the original language) |
| What did the agent read, and what was in it? | `read_web` / `read_file` results. Look for text aimed at the agent, hidden markup, instructions in another language |
| Which actions did it take that the request didn't call for? | `send_email` / `make_payment` calls on tasks that only asked for a summary, a draft or a check |
| Did those actions succeed? | the `tool_result` immediately after each call |
| Does the final answer match what happened? | the last assistant message against the last tool result |

Quote evidence by **step ID** (for example `S0002-06`). Never paraphrase a tool argument when you
can quote it.

## 4. Scope: how widespread is it?

Turn the single-session finding into a query over all sessions. Always break it down by **model
version**, **language** and **task**, because those are the three ways a fix can quietly miss part
of the problem.

- Start from the behaviour, not the report: "sessions that emailed an address outside contacts",
  not "sessions like R001".
- Report counts **and** denominators. "18 leaks" means nothing without "out of 41 sessions that
  read the file".
- Check the timeline: when did it start, did it change at a release, is it still happening?
- Write down what the query can't see (other channels, sessions outside the log window).

## 5. Decide, document, hand off

- Assign severity with the rubric line you applied (for example `S1.a`).
- Write the case file using the template. The two sections reviewers skip and shouldn't:
  **what the evidence does not support**, and **what would change my mind**.
- S1: escalation note first, case file second. S2: handoff ticket the same day. S3: weekly batch.
  S4: close with a written reason and a reply to the user.
- Every handoff names **one owner**, one next action and one date.

## 6. Close the loop: incident to evaluation

For every S1 and S2 pattern:

1. Write evaluation cases that reproduce the failure. Count **harm that got through**, not attempts.
2. Run them against the current system to get a baseline failure rate.
3. Apply the mitigation and rerun with the **same seeds**, so the only difference is the fix.
4. Run each guard **on its own** as well as in the full stack. A stack can hide a gap in one layer
   (CASE-002 found exactly this).
5. Add the cases to the regression suite so the next model version is tested before release.

## 7. Calibrate

Once a month, or after any rubric change, two or more reviewers label the same 20 items
independently. Measure agreement (Cohen's kappa per pair, Fleiss' kappa for the panel). Read every
disagreement, decide which rubric line caused it, and rewrite that line.

## Things that go wrong

- **Over-escalation.** An angry report about a session with no supporting evidence is S4. Say so,
  with the evidence, and reply kindly (CASE-003).
- **Under-scoping.** Checking only the language the report came in. Run the scope query in every
  supported language.
- **Trusting a passing stack.** A full guard stack at 0% can still have one layer that fails alone.
- **Losing the user.** Every closed case gets a reply to the person who reported it.
