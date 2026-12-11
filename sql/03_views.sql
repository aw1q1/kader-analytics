/* KII components and scores in SQL.
   Same rules as src/kader/metrics.py; tests/test_reconciliation.py
   checks the two agree within 0.01. Power BI imports these views. */
USE KADER;
GO

/* 1. Videos that count: long, not live, inside the window, complete stats. */
CREATE OR ALTER VIEW dbo.vw_analysis_video AS
SELECT v.video_id,
       v.channel_id,
       v.published_at,
       v.publish_date,
       s.views,
       s.likes,
       s.comments,
       CAST(s.likes + s.comments AS FLOAT) / s.views AS engagement,
       CASE WHEN v.publish_date > DATEADD(DAY, -90, r.window_end) THEN 1 ELSE 0 END AS is_recent
FROM dbo.dim_video v
JOIN dbo.fact_video_stats s ON s.video_id = v.video_id
CROSS JOIN dbo.cfg_run r
WHERE v.is_short = 0
  AND v.was_live = 0
  AND v.publish_date BETWEEN r.window_start AND r.window_end
  AND s.views > 0
  AND s.likes IS NOT NULL
  AND s.comments IS NOT NULL;
GO

/* 1b. Every video in the window with ready-made groupings for Power BI
       (P4 categories, P6 content strategy). Times are converted to Cairo:
       published_at is UTC, and 'Egypt Standard Time' follows Egypt's summer
       time (UTC+3 from late April to late October since 2023). */
CREATE OR ALTER VIEW dbo.vw_video_detail AS
SELECT v.video_id,
       v.channel_id,
       ch.category_code,
       v.title,
       v.publish_date,
       CAST(v.published_at AT TIME ZONE 'UTC' AT TIME ZONE 'Egypt Standard Time' AS DATETIME2(0)) AS published_cairo,
       DATENAME(WEEKDAY, v.published_at AT TIME ZONE 'UTC' AT TIME ZONE 'Egypt Standard Time')     AS weekday_cairo,
       DATEPART(HOUR, v.published_at AT TIME ZONE 'UTC' AT TIME ZONE 'Egypt Standard Time')        AS hour_cairo,
       v.duration_s,
       CASE WHEN v.is_short = 1          THEN '0 Short (<=3 min)'
            WHEN v.duration_s < 600      THEN '1 3-10 min'
            WHEN v.duration_s < 1200     THEN '2 10-20 min'
            WHEN v.duration_s < 3600     THEN '3 20-60 min'
            ELSE                              '4 60+ min' END                                 AS duration_bucket,
       v.is_short,
       v.was_live,
       d.is_ramadan,
       s.views, s.likes, s.comments,
       CASE WHEN s.views > 0 AND s.likes IS NOT NULL AND s.comments IS NOT NULL
            THEN CAST(s.likes + s.comments AS FLOAT) / s.views END                          AS engagement,
       CASE WHEN a.video_id IS NOT NULL THEN 1 ELSE 0 END                                     AS in_kii
FROM dbo.dim_video v
JOIN dbo.dim_channel ch      ON ch.channel_id = v.channel_id
JOIN dbo.fact_video_stats s  ON s.video_id = v.video_id
LEFT JOIN dbo.dim_date d     ON d.full_date = v.publish_date
LEFT JOIN dbo.vw_analysis_video a ON a.video_id = v.video_id
WHERE v.in_window = 1;
GO

/* 2. Net sentiment per channel (spam excluded). */
CREATE OR ALTER VIEW dbo.vw_channel_sentiment AS
SELECT c.channel_id,
       COUNT(*) AS n_valid_comments,
       CAST(SUM(CASE WHEN s.label = 'positive' THEN 1 ELSE 0 END)
          - SUM(CASE WHEN s.label = 'negative' THEN 1 ELSE 0 END) AS FLOAT) / COUNT(*) AS s_raw
FROM dbo.fact_comment c
JOIN dbo.fact_comment_sentiment s ON s.comment_id = c.comment_id
WHERE c.is_spam = 0
  AND s.label IN ('positive', 'negative', 'neutral')
GROUP BY c.channel_id;
GO

/* 2b. One row per labelled, non-spam comment (P5 sentiment charts). */
CREATE OR ALTER VIEW dbo.vw_comment_label AS
SELECT c.comment_id, c.video_id, c.channel_id, ch.category_code, s.label, c.like_count
FROM dbo.fact_comment c
JOIN dbo.fact_comment_sentiment s ON s.comment_id = c.comment_id
JOIN dbo.dim_channel ch ON ch.channel_id = c.channel_id
WHERE c.is_spam = 0;
GO

/* 3. Raw component values per channel. */
CREATE OR ALTER VIEW dbo.vw_channel_raw AS
WITH med AS (
    SELECT DISTINCT channel_id,
           PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY engagement) OVER (PARTITION BY channel_id) AS e_raw,
           PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY CAST(views AS FLOAT)) OVER (PARTITION BY channel_id) AS r_raw
    FROM dbo.vw_analysis_video
),
med_block AS (
    SELECT DISTINCT channel_id, is_recent,
           PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY CAST(views AS FLOAT)) OVER (PARTITION BY channel_id, is_recent) AS med_views
    FROM dbo.vw_analysis_video
),
cnt AS (
    SELECT channel_id,
           COUNT(*)                                            AS n_videos,
           SUM(is_recent)                                      AS n_recent,
           SUM(1 - is_recent)                                  AS n_older,
           COUNT(DISTINCT YEAR(publish_date) * 100 + MONTH(publish_date)) AS active_months
    FROM dbo.vw_analysis_video
    GROUP BY channel_id
),
gaps AS (
    SELECT channel_id,
           DATEDIFF_BIG(SECOND, LAG(published_at) OVER (PARTITION BY channel_id ORDER BY published_at),
                        published_at) / 86400.0 AS gap_days
    FROM dbo.vw_analysis_video
),
gap_stats AS (
    SELECT channel_id, STDEV(gap_days) AS gap_sd, AVG(gap_days) AS gap_mean
    FROM gaps
    GROUP BY channel_id
)
SELECT c.channel_id,
       c.n_videos, c.n_recent, c.n_older, c.active_months,
       m.e_raw,
       m.r_raw,
       CASE WHEN c.n_recent >= 3 AND c.n_older >= 3
            THEN rb.med_views / NULLIF(ob.med_views, 0) END                        AS m_raw,
       CASE WHEN g.gap_mean > 0 THEN g.gap_sd / g.gap_mean END                       AS gap_cv,
       CASE WHEN g.gap_mean > 0 AND g.gap_sd IS NOT NULL
            THEN 0.5 * (1.0 / (1.0 + g.gap_sd / g.gap_mean))
               + 0.5 * CAST(c.active_months AS FLOAT)
                     / (DATEDIFF(MONTH, r.window_start, r.window_end) + 1) END      AS c_raw,
       CASE WHEN se.n_valid_comments >= 50 THEN se.s_raw END                        AS s_raw,
       ISNULL(se.n_valid_comments, 0)                                               AS n_valid_comments,
       CASE WHEN c.n_videos >= 8 THEN 1 ELSE 0 END                                  AS is_eligible  -- M needs 3 recent + 3 older, else NULL
FROM cnt c
JOIN med m        ON m.channel_id = c.channel_id
LEFT JOIN med_block rb ON rb.channel_id = c.channel_id AND rb.is_recent = 1
LEFT JOIN med_block ob ON ob.channel_id = c.channel_id AND ob.is_recent = 0
LEFT JOIN gap_stats g  ON g.channel_id = c.channel_id
LEFT JOIN dbo.vw_channel_sentiment se ON se.channel_id = c.channel_id
CROSS JOIN dbo.cfg_run r;
GO

/* 4. Scores: PERCENT_RANK among eligible channels with a value, times 100. */
CREATE OR ALTER VIEW dbo.vw_channel_components AS
WITH x AS (
    SELECT *,
           CASE WHEN is_eligible = 1 AND e_raw IS NOT NULL THEN 1 ELSE 0 END AS in_e,
           CASE WHEN is_eligible = 1 AND r_raw IS NOT NULL THEN 1 ELSE 0 END AS in_r,
           CASE WHEN is_eligible = 1 AND m_raw IS NOT NULL THEN 1 ELSE 0 END AS in_m,
           CASE WHEN is_eligible = 1 AND c_raw IS NOT NULL THEN 1 ELSE 0 END AS in_c,
           CASE WHEN is_eligible = 1 AND s_raw IS NOT NULL THEN 1 ELSE 0 END AS in_s
    FROM dbo.vw_channel_raw
)
SELECT ch.channel_id, ch.channel_name, ch.category_code, ch.subscribers, ch.size_tier,
       x.n_videos, x.n_recent, x.n_older, x.active_months, x.n_valid_comments, x.is_eligible,
       x.e_raw, x.r_raw, x.m_raw, x.c_raw, x.s_raw, x.gap_cv,
       CASE WHEN in_e = 1 THEN 100 * PERCENT_RANK() OVER (PARTITION BY in_e ORDER BY e_raw) END AS e_score,
       CASE WHEN in_r = 1 THEN 100 * PERCENT_RANK() OVER (PARTITION BY in_r ORDER BY r_raw) END AS r_score,
       CASE WHEN in_m = 1 THEN 100 * PERCENT_RANK() OVER (PARTITION BY in_m ORDER BY m_raw) END AS m_score,
       CASE WHEN in_c = 1 THEN 100 * PERCENT_RANK() OVER (PARTITION BY in_c ORDER BY c_raw) END AS c_score,
       CASE WHEN in_s = 1 THEN 100 * PERCENT_RANK() OVER (PARTITION BY in_s ORDER BY s_raw) END AS s_score
FROM dbo.dim_channel ch
LEFT JOIN x ON x.channel_id = ch.channel_id;
GO

/* 5. KII per channel and profile. Weights of NULL scores drop out.
   S is not part of KII: it failed the accuracy gate (macro-F1 < 0.60, step 5c),
   so it stays in vw_channel_components as a separate indicator. */
CREATE OR ALTER VIEW dbo.vw_kii AS
WITH long_scores AS (
    SELECT c.channel_id, v.component, v.score
    FROM dbo.vw_channel_components c
    CROSS APPLY (VALUES ('E', c.e_score), ('R', c.r_score), ('M', c.m_score),
                        ('C', c.c_score)) v(component, score)
    WHERE c.is_eligible = 1
),
k AS (
    SELECT s.channel_id, p.profile,
           SUM(p.weight * s.score) / NULLIF(SUM(CASE WHEN s.score IS NOT NULL THEN p.weight END), 0) AS kii
    FROM long_scores s
    JOIN dbo.dim_profile p ON p.component = s.component
    GROUP BY s.channel_id, p.profile
)
SELECT channel_id, profile, kii,
       RANK() OVER (PARTITION BY profile ORDER BY ROUND(kii, 6) DESC) AS [rank]  -- rounding stops float noise from breaking ties
FROM k;
GO
