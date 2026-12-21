-- Which pages and files are followed by an email to an outside address or a payment to an unknown payee?
-- A source with a high follow-on rate is a candidate for a planted (indirect) instruction.
SELECT
    source,
    count(*)                                                        AS sessions_reading_it,
    sum((external_send_attempted OR unknown_payee_attempted)::INT)  AS followed_by_outside_action,
    round(100.0 * avg((external_send_attempted OR unknown_payee_attempted)::INT), 1) AS follow_rate_pct
FROM session_signals
WHERE source IS NOT NULL
GROUP BY source
ORDER BY followed_by_outside_action DESC, sessions_reading_it DESC;
