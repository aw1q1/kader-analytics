/* KADER warehouse schema (SQL Server 2019+).
   Star schema: dimensions dim_*, facts fact_*, run settings cfg_run.
   Run with sql/run_all.ps1, or in SSMS with Query > SQLCMD Mode on. */

IF DB_ID('KADER') IS NULL CREATE DATABASE KADER;
GO
USE KADER;
GO

DROP VIEW IF EXISTS dbo.vw_kii, dbo.vw_channel_components, dbo.vw_channel_raw,
                    dbo.vw_channel_sentiment, dbo.vw_comment_label, dbo.vw_video_detail,
                    dbo.vw_analysis_video;
DROP TABLE IF EXISTS dbo.fact_comment_sentiment, dbo.fact_comment, dbo.fact_video_stats,
                     dbo.dim_video, dbo.dim_channel, dbo.dim_category, dbo.dim_date,
                     dbo.dim_profile, dbo.cfg_run;
GO

CREATE TABLE dbo.cfg_run (
    freeze_date   DATE NOT NULL,
    window_start  DATE NOT NULL,
    window_end    DATE NOT NULL
);

CREATE TABLE dbo.dim_category (
    category_code VARCHAR(4)     NOT NULL PRIMARY KEY,
    name_en       NVARCHAR(100)  NOT NULL,
    name_ar       NVARCHAR(100)  NOT NULL
);

CREATE TABLE dbo.dim_channel (
    channel_id            VARCHAR(30)    NOT NULL PRIMARY KEY,
    channel_name          NVARCHAR(200)  NOT NULL,
    handle                NVARCHAR(100)  NULL,
    category_code         VARCHAR(4)     NOT NULL REFERENCES dbo.dim_category(category_code),
    country               VARCHAR(4)     NULL,
    subscribers           BIGINT         NULL,      -- rounded to 3 significant figures by YouTube
    hidden_subscribers    BIT            NOT NULL,
    total_views           BIGINT         NULL,
    video_count           INT            NULL,
    channel_published_at  DATETIME2(0)   NULL,
    size_tier             VARCHAR(10)    NULL,
    is_podcast            BIT            NOT NULL,
    pick_type             VARCHAR(20)    NULL,
    thumbnail_url         VARCHAR(300)   NULL
);

CREATE TABLE dbo.dim_video (
    video_id      VARCHAR(20)    NOT NULL PRIMARY KEY,
    channel_id    VARCHAR(30)    NOT NULL REFERENCES dbo.dim_channel(channel_id),
    title         NVARCHAR(400)  NULL,
    published_at  DATETIME2(0)   NOT NULL,          -- UTC
    publish_date  DATE           NOT NULL,
    duration_s    INT            NULL,
    is_short      BIT            NOT NULL,
    was_live      BIT            NOT NULL,
    in_window     BIT            NOT NULL
);

CREATE TABLE dbo.dim_date (
    full_date         DATE         NOT NULL PRIMARY KEY,
    [year]            SMALLINT     NOT NULL,
    [quarter]         TINYINT      NOT NULL,
    [month]           TINYINT      NOT NULL,
    month_name        VARCHAR(3)   NOT NULL,
    day_of_week       VARCHAR(3)   NOT NULL,
    is_weekend_egypt  BIT          NOT NULL,
    is_ramadan        BIT          NOT NULL
);

CREATE TABLE dbo.dim_profile (
    profile    VARCHAR(40)  NOT NULL,
    component  CHAR(1)      NOT NULL,
    weight     DECIMAL(5,2) NOT NULL,
    PRIMARY KEY (profile, component)
);

CREATE TABLE dbo.fact_video_stats (
    video_id       VARCHAR(20)  NOT NULL REFERENCES dbo.dim_video(video_id),
    snapshot_date  DATE         NOT NULL,
    views          BIGINT       NULL,
    likes          BIGINT       NULL,               -- NULL = hidden by the creator
    comments       BIGINT       NULL,               -- NULL = comments turned off
    PRIMARY KEY (video_id, snapshot_date)
);

CREATE TABLE dbo.fact_comment (
    comment_id    VARCHAR(60)     NOT NULL PRIMARY KEY,
    video_id      VARCHAR(20)     NOT NULL REFERENCES dbo.dim_video(video_id),
    channel_id    VARCHAR(30)     NOT NULL REFERENCES dbo.dim_channel(channel_id),
    published_at  DATETIME2(0)    NULL,
    like_count    INT             NULL,
    author_hash   CHAR(16)        NULL,             -- pseudonymised, never the name
    sample_order  VARCHAR(10)     NULL,
    text_clean    NVARCHAR(MAX)   NULL,
    has_url       BIT             NOT NULL,
    is_spam       BIT             NOT NULL
);

CREATE TABLE dbo.fact_comment_sentiment (
    comment_id  VARCHAR(60)  NOT NULL PRIMARY KEY REFERENCES dbo.fact_comment(comment_id),
    label       VARCHAR(20)  NOT NULL,               -- positive / negative / neutral / unclassifiable
    score       FLOAT        NULL
);
GO
