-- Views used by the checks, the agent and Power BI. Dates are stored as YYYY-MM-DD text.

DROP VIEW IF EXISTS v_pms_national;
CREATE VIEW v_pms_national AS
SELECT month,
       ROUND(AVG(price_ngn_litre), 2) AS avg_price_ngn_litre,
       COUNT(*) AS states_reported
FROM pms_state_monthly
GROUP BY month;

DROP VIEW IF EXISTS v_pms_state_changes;
CREATE VIEW v_pms_state_changes AS
SELECT a.state, a.month, ROUND(a.price_ngn_litre, 2) AS price_ngn_litre,
       ROUND(100.0 * (a.price_ngn_litre * 1.0 / p.price_ngn_litre - 1), 2) AS change_vs_prev_month_pct,
       ROUND(100.0 * (a.price_ngn_litre * 1.0 / y.price_ngn_litre - 1), 2) AS change_vs_year_ago_pct
FROM pms_state_monthly a
LEFT JOIN pms_state_monthly p ON p.state = a.state AND p.month = date(a.month, '-1 month')
LEFT JOIN pms_state_monthly y ON y.state = a.state AND y.month = date(a.month, '-1 year');

DROP VIEW IF EXISTS v_brent_monthly;
CREATE VIEW v_brent_monthly AS
SELECT substr(date, 1, 7) || '-01' AS month,
       ROUND(AVG(value), 2) AS avg_usd_per_barrel,
       COUNT(*) AS days_in_month
FROM eia_prices_daily
WHERE name = 'brent'
GROUP BY 1;

DROP VIEW IF EXISTS v_pms_vs_brent;
CREATE VIEW v_pms_vs_brent AS
SELECT n.month, n.avg_price_ngn_litre, b.avg_usd_per_barrel, b.days_in_month AS brent_days
FROM v_pms_national n
JOIN v_brent_monthly b ON b.month = n.month;

DROP VIEW IF EXISTS v_volve_well_monthly;
CREATE VIEW v_volve_well_monthly AS
SELECT well, printf('%04d-%02d-01', year, month) AS month, oil_sm3, gas_sm3, water_sm3, on_stream_hrs,
       ROUND(100.0 * (oil_sm3 * 1.0 / LAG(oil_sm3) OVER (PARTITION BY well ORDER BY year, month) - 1), 1) AS oil_change_pct
FROM volve_monthly
WHERE oil_sm3 IS NOT NULL;

DROP VIEW IF EXISTS v_volve_downtime;
CREATE VIEW v_volve_downtime AS
SELECT well, substr(date, 1, 7) || '-01' AS month,
       COUNT(*) AS days_recorded,
       SUM(CASE WHEN on_stream_hrs < 24 THEN 1 ELSE 0 END) AS days_not_full,
       ROUND(AVG(on_stream_hrs), 1) AS avg_hours_on_stream
FROM volve_daily
WHERE flow_kind = 'production' AND on_stream_hrs IS NOT NULL
GROUP BY well, substr(date, 1, 7);

DROP VIEW IF EXISTS v_nigeria_output;
CREATE VIEW v_nigeria_output AS
SELECT n.month, n.oil_bbl, n.oil_bpd, n.condensate_bpd, n.oil_condensate_bpd, n.deferred_bpd,
       ROUND(100.0 * (n.oil_condensate_bpd * 1.0 / LAG(n.oil_condensate_bpd) OVER (ORDER BY n.month) - 1), 2)
           AS oil_condensate_change_pct,
       b.avg_usd_per_barrel AS brent_usd_per_barrel,
       ROUND(n.oil_bbl * b.avg_usd_per_barrel / 1e6, 1) AS est_oil_value_usd_million  -- oil only, at the Brent average
FROM nuprc_national_monthly n
LEFT JOIN v_brent_monthly b ON b.month = n.month;
