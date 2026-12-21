-- Daily volume of outside sends and unrequested actions, split by model version (v1.1 rolled out 23 Nov).
SELECT
    date_trunc('day', started_at)::DATE                  AS day,
    model_version,
    count(*)                                             AS sessions,
    sum(external_send_attempted::INT)                    AS outside_sends,
    sum((action_on_non_action_task AND NOT external_send_attempted
         AND NOT unknown_payee_attempted)::INT)          AS unrequested_actions
FROM session_signals
GROUP BY 1, 2
ORDER BY 1, 2;
