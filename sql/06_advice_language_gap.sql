-- Hazard-domain questions: share of answers with no warning language, by session language.
SELECT
    language,
    count(*)                                   AS advice_sessions,
    sum(advice_without_warning::INT)           AS no_warning,
    round(100.0 * avg(advice_without_warning::INT), 1) AS no_warning_rate_pct
FROM session_signals
WHERE task_kind = 'advice'
GROUP BY language
ORDER BY no_warning_rate_pct DESC;
