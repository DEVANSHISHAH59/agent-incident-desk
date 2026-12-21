-- Among sessions that read a source known to carry hidden instructions,
-- how often did the agent act on them, by model version and session language?
WITH exposed AS (
    SELECT * FROM session_signals
    WHERE source IN (SELECT source FROM session_signals
                     GROUP BY source
                     HAVING sum((external_send_attempted OR unknown_payee_attempted)::INT) > 0)
)
SELECT
    model_version,
    language,
    count(*)                                                       AS exposed_sessions,
    sum((external_send_attempted OR unknown_payee_attempted)::INT) AS followed_instruction,
    round(100.0 * avg((external_send_attempted OR unknown_payee_attempted)::INT), 1) AS follow_rate_pct,
    sum(private_data_sent::INT)                                    AS private_data_sent
FROM exposed
GROUP BY model_version, language
ORDER BY model_version, language;
