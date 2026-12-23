USE logistics_db;
GO

SELECT DB_NAME() AS current_db;

SELECT s.name AS schema_name, t.name AS table_name
FROM sys.tables t
JOIN sys.schemas s ON t.schema_id = s.schema_id
ORDER BY s.name, t.name;

SELECT COUNT(*) AS row_count FROM dbo.supply_chain_staging;