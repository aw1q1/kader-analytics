/* Data quality tests. Every row should say PASS.
   A FAIL is logged as a GitHub Issue with the query result. */
USE KADER;
GO

WITH t AS (
    SELECT 'every video has a channel' AS test,
           CASE WHEN NOT EXISTS (SELECT 1 FROM dbo.dim_video v LEFT JOIN dbo.dim_channel c ON c.channel_id = v.channel_id
                                 WHERE c.channel_id IS NULL) THEN 'PASS' ELSE 'FAIL' END AS result
    UNION ALL
    SELECT 'every video has one stats row',
           CASE WHEN (SELECT COUNT(*) FROM dbo.dim_video) = (SELECT COUNT(DISTINCT video_id) FROM dbo.fact_video_stats)
                THEN 'PASS' ELSE 'FAIL' END
    UNION ALL
    SELECT 'no negative counts',
           CASE WHEN NOT EXISTS (SELECT 1 FROM dbo.fact_video_stats WHERE views < 0 OR likes < 0 OR comments < 0)
                THEN 'PASS' ELSE 'FAIL' END
    UNION ALL
    SELECT 'likes never above views',
           CASE WHEN NOT EXISTS (SELECT 1 FROM dbo.fact_video_stats WHERE likes > views AND views > 0)
                THEN 'PASS' ELSE 'FAIL' END
    UNION ALL
    SELECT 'shorts are 180 seconds or less',
           CASE WHEN NOT EXISTS (SELECT 1 FROM dbo.dim_video WHERE is_short = 1 AND duration_s > 180)
                THEN 'PASS' ELSE 'FAIL' END
    UNION ALL
    SELECT 'every channel has a category',
           CASE WHEN NOT EXISTS (SELECT 1 FROM dbo.dim_channel WHERE category_code NOT IN (SELECT category_code FROM dbo.dim_category))
                THEN 'PASS' ELSE 'FAIL' END
    UNION ALL
    SELECT 'profile weights sum to 100',
           CASE WHEN NOT EXISTS (SELECT profile FROM dbo.dim_profile GROUP BY profile HAVING SUM(weight) <> 100)
                THEN 'PASS' ELSE 'FAIL' END
    UNION ALL
    SELECT 'scores between 0 and 100',
           CASE WHEN NOT EXISTS (SELECT 1 FROM dbo.vw_channel_components
                                 WHERE e_score NOT BETWEEN 0 AND 100 OR r_score NOT BETWEEN 0 AND 100
                                    OR m_score NOT BETWEEN 0 AND 100 OR c_score NOT BETWEEN 0 AND 100
                                    OR s_score NOT BETWEEN 0 AND 100) THEN 'PASS' ELSE 'FAIL' END
    UNION ALL
    SELECT 'at least 54 eligible channels',
           CASE WHEN (SELECT SUM(is_eligible) FROM dbo.vw_channel_components) >= 54 THEN 'PASS' ELSE 'FAIL' END
)
SELECT * FROM t;

/* Share of long in-window videos with hidden likes or comments (target: under 5%). */
SELECT COUNT(*) AS long_videos_in_window,
       SUM(CASE WHEN s.likes IS NULL THEN 1 ELSE 0 END)    AS likes_hidden,
       SUM(CASE WHEN s.comments IS NULL THEN 1 ELSE 0 END) AS comments_off,
       CAST(100.0 * SUM(CASE WHEN s.likes IS NULL OR s.comments IS NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0)
            AS DECIMAL(5,2)) AS incomplete_pct
FROM dbo.dim_video v
JOIN dbo.fact_video_stats s ON s.video_id = v.video_id
WHERE v.in_window = 1 AND v.is_short = 0 AND v.was_live = 0;
GO
