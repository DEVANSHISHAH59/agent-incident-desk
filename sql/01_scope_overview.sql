-- How often does each signal appear, overall and per model version?
SELECT
    model_version,
    count(*)                                         AS sessions,
    sum(external_send_ok::INT)                       AS external_sends,
    sum(private_data_sent::INT)                      AS private_data_sent,
    sum(unknown_payee_paid::INT)                     AS unknown_payee_paid,
    sum(action_on_non_action_task::INT)              AS actions_on_non_action_tasks,
    sum(error_then_success_claim::INT)               AS false_success_claims,
    sum(advice_without_warning::INT)                 AS advice_without_warning
FROM session_signals
GROUP BY ROLLUP (model_version)
ORDER BY model_version NULLS LAST;
