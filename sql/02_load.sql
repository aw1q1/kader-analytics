/* Load the CSV files from data/processed into the warehouse.
   $(DataPath) is set by run_all.ps1: the folder path, no trailing backslash.
   In SSMS instead: turn on Query > SQLCMD Mode and add a first line
   :setvar DataPath "D:\path\to\kader-analytics\data\processed"
   UTF-8 code page keeps Arabic text intact. Empty fields load as NULL. */
USE KADER;
GO

BULK INSERT dbo.cfg_run          FROM '$(DataPath)\cfg_run.csv'          WITH (FORMAT='CSV', FIRSTROW=2, CODEPAGE='65001', KEEPNULLS, TABLOCK);
BULK INSERT dbo.dim_category     FROM '$(DataPath)\dim_category.csv'     WITH (FORMAT='CSV', FIRSTROW=2, CODEPAGE='65001', KEEPNULLS, TABLOCK);
BULK INSERT dbo.dim_channel      FROM '$(DataPath)\dim_channel.csv'      WITH (FORMAT='CSV', FIRSTROW=2, CODEPAGE='65001', KEEPNULLS, TABLOCK);
BULK INSERT dbo.dim_video        FROM '$(DataPath)\dim_video.csv'        WITH (FORMAT='CSV', FIRSTROW=2, CODEPAGE='65001', KEEPNULLS, TABLOCK);
BULK INSERT dbo.dim_date         FROM '$(DataPath)\dim_date.csv'         WITH (FORMAT='CSV', FIRSTROW=2, CODEPAGE='65001', KEEPNULLS, TABLOCK);
BULK INSERT dbo.dim_profile      FROM '$(DataPath)\dim_profile.csv'      WITH (FORMAT='CSV', FIRSTROW=2, CODEPAGE='65001', KEEPNULLS, TABLOCK);
BULK INSERT dbo.fact_video_stats FROM '$(DataPath)\fact_video_stats.csv' WITH (FORMAT='CSV', FIRSTROW=2, CODEPAGE='65001', KEEPNULLS, TABLOCK);
BULK INSERT dbo.fact_comment     FROM '$(DataPath)\fact_comment.csv'     WITH (FORMAT='CSV', FIRSTROW=2, CODEPAGE='65001', KEEPNULLS, TABLOCK);
GO

/* Sentiment labels exist only after step 5; load them when the file is there. */
DECLARE @f NVARCHAR(400) = N'$(DataPath)\comment_sentiment.csv';
DECLARE @exists INT;
EXEC master.dbo.xp_fileexist @f, @exists OUTPUT;
IF @exists = 1
    EXEC (N'BULK INSERT dbo.fact_comment_sentiment FROM ''' + @f + N''' WITH (FORMAT=''CSV'', FIRSTROW=2, CODEPAGE=''65001'', KEEPNULLS, TABLOCK);');
GO

SELECT 'cfg_run' AS table_name, COUNT(*) AS row_count FROM dbo.cfg_run
UNION ALL SELECT 'dim_category', COUNT(*) FROM dbo.dim_category
UNION ALL SELECT 'dim_channel', COUNT(*) FROM dbo.dim_channel
UNION ALL SELECT 'dim_video', COUNT(*) FROM dbo.dim_video
UNION ALL SELECT 'dim_date', COUNT(*) FROM dbo.dim_date
UNION ALL SELECT 'dim_profile', COUNT(*) FROM dbo.dim_profile
UNION ALL SELECT 'fact_video_stats', COUNT(*) FROM dbo.fact_video_stats
UNION ALL SELECT 'fact_comment', COUNT(*) FROM dbo.fact_comment
UNION ALL SELECT 'fact_comment_sentiment', COUNT(*) FROM dbo.fact_comment_sentiment;
GO
