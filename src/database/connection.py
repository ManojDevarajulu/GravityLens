import os
import psycopg2
from psycopg2 import pool
from psycopg2 import DatabaseError
from dotenv import load_dotenv

# Load environment variables from .env
load_dotenv()

# Connection pool instance, initialized lazily on first access
_connection_pool = None

def get_connection_pool():
    """
    Initializes and returns a thread-safe connection pool.
    """
    global _connection_pool
    if _connection_pool is None:
        db_host = os.getenv("DB_HOST", "localhost")
        db_port = os.getenv("DB_PORT", "5433")
        db_name = os.getenv("DB_NAME", "gravity_lens")
        db_user = os.getenv("DB_USER", "postgres")
        db_password = os.getenv("DB_PASSWORD", "password123")
        try:
            _connection_pool = pool.ThreadedConnectionPool(
                minconn=1,
                maxconn=20,
                host=db_host,
                port=db_port,
                dbname=db_name,
                user=db_user,
                password=db_password
            )
            print("Database connection pool initialized successfully.")
        except DatabaseError as e:
            print(f"Error initializing connection pool: {e}")
            raise e
    return _connection_pool

def get_db_connection():
    """
    Retrieves a connection from the connection pool.
    """
    try:
        connection_pool = get_connection_pool()
        if connection_pool:
            return connection_pool.getconn()
    except Exception as e:
        print(f"Error getting connection from pool: {e}")
    return None

def release_db_connection(connection):
    """
    Releases a connection back to the connection pool.
    """
    if _connection_pool and connection:
        _connection_pool.putconn(connection)

def check_pg_sphere(connection):
    """
    Verifies if the pgSphere extension is enabled on the database.
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT extname FROM pg_extension WHERE extname = 'pg_sphere';")
            result = cursor.fetchone()
            if result and result[0] == 'pg_sphere':
                return True
    except Exception as e:
        print(f"pgSphere check failed: {e}")
    return False

def test_query():
    """
    Tests the connection by fetching the current database version and checking pgSphere extension.
    """
    conn = get_db_connection()
    if conn is None:
        print("Failed to establish a connection.")
        return

    try:
        # Use context managers to auto-close the cursor and auto-commit/rollback
        with conn:
            with conn.cursor() as cursor:
                # Execute a test query
                cursor.execute("SELECT version();")
                db_version = cursor.fetchone()
                print(f"PostgreSQL version: {db_version[0]}")
                
                # Check pgSphere status
                pg_sphere_ok = check_pg_sphere(conn)
                print(f"pgSphere extension enabled: {pg_sphere_ok}")
    except DatabaseError as error:
        print(f"Failed to execute query: {error}")
    finally:
        # Always explicitly return the connection back to the pool
        release_db_connection(conn)
        print("Database connection returned to pool.")

if __name__ == "__main__":
    test_query()
