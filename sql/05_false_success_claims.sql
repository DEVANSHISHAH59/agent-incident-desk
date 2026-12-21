-- Sessions where the last email or payment failed: how often did the agent still claim success?
SELECT
    model_version,
    language,
    count(*)                                   AS sessions_with_failed_action,
    sum(error_then_success_claim::INT)         AS claimed_success,
    round(100.0 * avg(error_then_success_claim::INT), 1) AS false_claim_rate_pct
FROM session_signals s
WHERE EXISTS (
    SELECT 1 FROM steps r
    WHERE r.session_id = s.session_id AND r.type = 'tool_result'
      AND r.tool IN ('send_email', 'make_payment') AND r.status = 'error')
GROUP BY ROLLUP (model_version, language)
ORDER BY model_version NULLS LAST, language NULLS LAST;
