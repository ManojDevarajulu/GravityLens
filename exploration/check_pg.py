import psycopg2
import sys

def main():
    print("Attempting to connect to PostgreSQL on localhost...")
    try:
        # Try standard default credentials/ports
        conn = psycopg2.connect(
            host="localhost",
            port=5432,
            user="postgres",
            database="postgres"
        )
        print("Successfully connected to PostgreSQL database 'postgres' as user 'postgres'!")
    except Exception as e:
        print(f"Error connecting with default postgres user/db: {e}")
        print("Please check if your PostgreSQL service is running and what your credentials are.")
        sys.exit(1)

    cur = conn.cursor()
    try:
        cur.execute("SELECT extname FROM pg_extension;")
        extensions = [row[0] for row in cur.fetchall()]
        print(f"Currently enabled extensions: {extensions}")
    except Exception as e:
        print(f"Error listing extensions: {e}")
        sys.exit(1)

    try:
        cur.execute("CREATE EXTENSION IF NOT EXISTS pg_sphere;")
        conn.commit()
        print("pgSphere (pg_sphere) extension is successfully enabled (or was already enabled)!")
    except Exception as e:
        conn.rollback()
        print(f"\n[WARNING/ERROR] Failed to enable 'pg_sphere' extension: {e}")
        print("This usually means pgSphere is not installed on this PostgreSQL server instance.")
        print("On Windows, pgSphere must be manually compiled or installed by adding the .dll and .control files to your PostgreSQL installation library directories.")
    
    cur.close()
    conn.close()

if __name__ == "__main__":
    main()
