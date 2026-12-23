-- ====================================================================
-- PART 1: Server-level login (run in master)
-- ====================================================================
-- ====================================================================
-- PART 1: Server-level login (run in master)
-- ====================================================================
USE master;
GO

IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = N'USR_FDE_RO')
BEGIN
    CREATE LOGIN USR_FDE_RO WITH PASSWORD = 'AgentPassword2026!';
END;
GO

-- ====================================================================
-- PART 2: Schema, semantic view, user, and least-privilege grants
-- ====================================================================
USE logistics_db;
GO

IF SCHEMA_ID(N'FDE_VIEWS') IS NULL
    EXEC('CREATE SCHEMA FDE_VIEWS');
GO

CREATE OR ALTER VIEW FDE_VIEWS.VW_ACTIVE_FLEET AS
SELECT
    timestamp                AS [Timestamp],
    vehicle_gps_latitude     AS [Latitude],
    vehicle_gps_longitude    AS [Longitude],
    TRY_CAST(iot_temperature AS FLOAT) AS [Current_Temperature_C],
    cargo_condition_status   AS [Cargo_Condition_Code],
    risk_classification      AS [Risk_Classification],
    delay_probability        AS [Delay_Probability],
    port_congestion_level    AS [Port_Congestion_Level],
    route_risk_level         AS [Route_Risk_Index]
FROM dbo.supply_chain_staging;
GO

IF USER_ID(N'USR_FDE_RO') IS NULL
    CREATE USER USR_FDE_RO FOR LOGIN USR_FDE_RO;
GO

-- Grant only the semantic view
GRANT SELECT ON FDE_VIEWS.VW_ACTIVE_FLEET TO USR_FDE_RO;

-- Explicitly block direct reads on the raw staging table
DENY SELECT ON dbo.supply_chain_staging TO USR_FDE_RO;

-- Block mutations and DDL in dbo (note: views in FDE_VIEWS still read dbo.supply_chain_staging
-- via ownership chaining as long as both are owned by dbo / same owner)
DENY INSERT, UPDATE, DELETE, ALTER ON SCHEMA::dbo TO USR_FDE_RO;
GO