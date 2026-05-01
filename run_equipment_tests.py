import os
import sys
import io

os.environ["FLASK_ENV"] = "testing"
os.environ["APP_SETTINGS"] = "fittrackee.config.TestingConfig"
os.environ["DATABASE_TEST_URL"] = "postgresql://postgres:postgres@localhost:5432/fittrackee_test"
os.environ["DATABASE_URL"] = os.environ["DATABASE_TEST_URL"]
os.environ["UPLOAD_FOLDER"] = "/tmp/FitTrackee"
os.environ["APP_LOG"] = "/tmp/FitTrackee/fittrackee.log"
os.environ["AUTHLIB_INSECURE_TRANSPORT"] = "1"

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

print("=" * 60)
print("Checking database connection...")
print("=" * 60)

try:
    conn = psycopg2.connect(
        host="localhost",
        port="5432",
        user="postgres",
        password="postgres",
        database="postgres"
    )
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    cursor = conn.cursor()
    print("OK: Connected to PostgreSQL server")
    
    cursor.execute("SELECT 1 FROM pg_database WHERE datname = 'fittrackee_test'")
    exists = cursor.fetchone()
    
    if not exists:
        print("Creating database 'fittrackee_test'...")
        cursor.execute("CREATE DATABASE fittrackee_test")
        print("OK: Database created")
    else:
        print("OK: Database 'fittrackee_test' exists")
    
    cursor.close()
    conn.close()
    
    conn_test = psycopg2.connect(
        host="localhost",
        port="5432",
        user="postgres",
        password="postgres",
        database="fittrackee_test"
    )
    cursor_test = conn_test.cursor()
    
    cursor_test.execute("SELECT PostGIS_version()")
    postgis_version = cursor_test.fetchone()
    print(f"OK: PostGIS version: {postgis_version[0]}")
    
    cursor_test.close()
    conn_test.close()
    
    print("")
    print("=" * 60)
    print("Database setup complete!")
    print("=" * 60)
    
except psycopg2.OperationalError as e:
    print(f"ERROR: Database connection failed: {e}")
    print("")
    print("=" * 60)
    print("ERROR: PostgreSQL is not running or credentials are wrong!")
    print("=" * 60)
    print("")
    print("Please ensure:")
    print("  1. PostgreSQL is installed and running")
    print("  2. PostGIS extension is installed")
    print("  3. Database 'fittrackee_test' exists or can be created")
    print("  4. User 'postgres' with password 'postgres' has permissions")
    print("")
    print("Or update DATABASE_TEST_URL in the script with correct credentials.")
    sys.exit(1)
except Exception as e:
    print(f"ERROR: {e}")
    if "PostGIS" in str(e):
        print("")
        print("=" * 60)
        print("ERROR: PostGIS extension is not installed!")
        print("=" * 60)
        print("")
        print("Please install PostGIS extension:")
        print("  - On Windows: Use Stack Builder to install PostGIS")
        print("  - Or run: CREATE EXTENSION postgis; in the database")
    sys.exit(1)

print("")
print("=" * 60)
print("Now running tests...")
print("=" * 60)

import pytest
sys.exit(pytest.main([
    "fittrackee/tests/equipments/test_equipment_stats_sync.py",
    "-v",
    "--tb=short"
]))
