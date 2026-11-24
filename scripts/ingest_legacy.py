import os
import urllib.parse
from pathlib import Path
from dotenv import load_dotenv
import pandas as pd
from sqlalchemy import create_engine

# Resolve paths
script_dir = Path(__file__).resolve().parent
# If scripts/ is a direct subfolder of your project root, .parent goes up one level:
project_root = script_dir.parent

load_dotenv(project_root / ".env")

data_path = project_root / "data" / "raw" / "dynamic_supply_chain_logistics_dataset.csv"

db_host = os.getenv("SQL_SERVER_HOST", "127.0.0.1")
db_port = os.getenv("SQL_SERVER_PORT", "1433")
db_user = os.getenv("SQL_ADMIN_USER", "sa")
db_password = os.getenv("SQL_ADMIN_PASSWORD", "FdeEnterprisePass123!")

# 1. Load the raw dataset
print(f"Loading CSV from {data_path}...")
df = pd.read_csv(data_path)

# 2. Map clean columns to legacy enterprise schema
legacy_mapping = {
    'timestamp': 'TS_UTC',
    'vehicle_gps_latitude': 'V_LAT',
    'vehicle_gps_longitude': 'V_LON',
    'iot_temperature': 'IOT_TEMP_VAL_C',
    'cargo_condition_status': 'CGO_COND_CD',
    'risk_classification': 'RISK_CLS_TXT',
    'delay_probability': 'DELAY_PROB_DEC',
    'port_congestion_level': 'PRT_CNG_LVL',
    'route_risk_level': 'RT_RSK_IDX'
}

# Keep only existing mapped columns and rename
df_legacy = df[list(legacy_mapping.keys())].rename(columns=legacy_mapping)

# Add legacy system ingestion flag
df_legacy['SYS_INGEST_FLAG'] = 'Y'

# 3. Connect to Docker MSSQL Server
print("Connecting to legacy MSSQL Database...")
connection_string = (
    "DRIVER={ODBC Driver 18 for SQL Server};"
    f"SERVER={db_host},{db_port};"
    f"DATABASE=master;"
    f"UID={db_user};"
    f"PWD={db_password};"
    "Encrypt=yes;"
    "TrustServerCertificate=yes;"
    "Connection Timeout=30;"
)

params = urllib.parse.quote_plus(connection_string)
engine = engine = create_engine(
    f"mssql+pymssql://{db_user}:{db_password}@{db_host}:{db_port}/master"# Significantly speeds up bulk pandas inserts with pyodbc
)

# 4. Ingest data into the target table
table_name = 'TBL_SC_FLEET_HIST_RAW'
print(f"Ingesting {len(df_legacy)} rows into {table_name}. This may take a moment...")

df_legacy.to_sql(
    table_name,
    engine,
    if_exists='replace',
    index=False,
    schema='dbo',
    chunksize=1000  # Ingest in chunks to prevent memory spikes
)

print("✅ Legacy data ingestion complete!")