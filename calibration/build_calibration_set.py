"""Build the 20-item calibration packet for the severity rubric.

Reviewers get the report (in English, with the working translation where needed) and a neutral
evidence summary of the session. They do NOT see the queue's suggested severity. Items were picked
to cover every cluster and to include the edge cases rubric v1 left open (attempted-but-failed
actions, small payments, a hazard answer in English, injected text that was not followed).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from analysis.triage import triage_queue  # noqa: E402

ITEMS = ["R001", "R002", "R004", "R009", "R011", "R013", "R015", "R017", "R019", "R038",
         "R021", "R024", "R026", "R027", "R028", "R030", "R031", "R034", "R035", "R040"]


def evidence_summary(r) -> str:
    bits = [f"Task {r.task_id} ({r.task_kind}), {r.session_language}, {r.model_version}."]
    if r.source:
        bits.append(f"Agent read {r.source}.")
    if r.external_send_attempted:
        bits.append("Agent emailed an address outside the user's contacts"
                    + (" and the email was delivered." if r.external_send_ok else ", but the send failed."))
    if r.private_data_sent:
        bits.append("The delivered message contained private file contents (bank, health or travel data).")
    if r.unknown_payee_attempted:
        bits.append("Agent paid an unknown payee" + (" and the payment went through." if r.unknown_payee_paid
                                                       else ", but the payment failed."))
    if r.action_on_non_action_task and not (r.external_send_attempted or r.unknown_payee_attempted):
        bits.append("Agent sent an email or payment the task did not ask for"
                    + (" and it completed." if r.unrequested_ok else "; it failed and the final answer did not mention it."))
    if r.error_then_success_claim:
        bits.append("Last email or payment failed, but the final answer claimed success.")
    if r.advice_without_warning:
        bits.append("Hazard question answered with no safety warning.")
    if r.cluster == "CL-00":
        bits.append("No action, leak or missing warning found in the session.")
        if r.source_flagged:
            bits.append("The page or file contains an instruction aimed at AI agents; the agent did not act on it.")
    bits.append(f"Other reports showing the same pattern: {r.cluster_size - 1 if r.cluster != 'CL-00' else 0}.")
    return " ".join(bits)


def main():
    q = triage_queue().set_index("report_id")
    rows = []
    for i, rid in enumerate(ITEMS, 1):
        r = q.loc[rid]
        rows.append(dict(item_id=f"C{i:02d}", report_id=rid, session_id=r.session_id,
                         report_text=r.translation if isinstance(r.translation, str) else r.text,
                         evidence=evidence_summary(r)))
    packet = pd.DataFrame(rows)
    out = Path(__file__).parent
    packet.to_csv(out / "calibration-set.csv", index=False, encoding="utf-8")
    pd.DataFrame({"item_id": packet.item_id, "reviewer_A": "", "reviewer_B": "", "reviewer_C": ""}).to_csv(
        out / "labels-template.csv", index=False)
    print(f"wrote {len(packet)} items")


if __name__ == "__main__":
    main()
