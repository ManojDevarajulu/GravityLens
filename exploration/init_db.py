import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
import getpass
import sys
import os

def main():
    print("====================================================")
    print("GRAVLENS-MMA DATABASE INITIALIZATION SCRIPT")
    print("====================================================")

    # Prompt user for PostgreSQL connection details
    db_host = input("Database Host [localhost]: ").strip() or "localhost"
    db_port = input("Database Port [5432]: ").strip() or "5432"
    db_user = input("Database User [postgres]: ").strip() or "postgres"
    db_password = getpass.getpass("Database Password: ")

    # 1. Connect to default 'postgres' database to create the new database
    try:
        conn = psycopg2.connect(
            host=db_host,
            port=db_port,
            user=db_user,
            password=db_password,
            database="postgres"
        )
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cur = conn.cursor()
    except Exception as e:
        print(f"\n[ERROR] Failed to connect to default database 'postgres': {e}")
        print("Please verify that your PostgreSQL service is running and credentials are correct.")
        sys.exit(1)

    db_name = "gravity_lens"
    
    # 2. Create the 'gravity_lens' database if it doesn't exist
    try:
        cur.execute(f"SELECT 1 FROM pg_database WHERE datname='{db_name}';")
        exists = cur.fetchone()
        if not exists:
            print(f"Creating database '{db_name}'...")
            cur.execute(f"CREATE DATABASE {db_name};")
            print(f"Database '{db_name}' created successfully.")
        else:
            print(f"Database '{db_name}' already exists.")
    except Exception as e:
        print(f"[ERROR] Failed to create database: {e}")
        cur.close()
        conn.close()
        sys.exit(1)
    
    cur.close()
    conn.close()

    # 3. Connect to the new 'gravity_lens' database and run DDL
    print(f"\nConnecting to database '{db_name}'...")
    try:
        conn = psycopg2.connect(
            host=db_host,
            port=db_port,
            user=db_user,
            password=db_password,
            database=db_name
        )
        cur = conn.cursor()
    except Exception as e:
        print(f"[ERROR] Failed to connect to '{db_name}': {e}")
        sys.exit(1)

    ddl_path = os.path.join("docs", "ddl.sql")
    if not os.path.exists(ddl_path):
        print(f"[ERROR] DDL schema file not found at {ddl_path}")
        cur.close()
        conn.close()
        sys.exit(1)

    print(f"Executing schema definition script: {ddl_path}...")
    try:
        with open(ddl_path, "r") as f:
            ddl_sql = f.read()
        cur.execute(ddl_sql)
        conn.commit()
        print("\n[SUCCESS] Extension pg_sphere enabled, all tables created, and spatial indexes built successfully!")
    except Exception as e:
        conn.rollback()
        print(f"\n[ERROR] Failed to execute DDL schema: {e}")
        print("\nNote: If this is an error about pg_sphere not being available, please ensure you")
        print("copied the pgSphere .dll and .control files to your PostgreSQL 16 directory and restarted the service.")
    finally:
        cur.close()
        conn.close()

if __name__ == "__main__":
    main()
