
from backend.database import engine

try:
    with engine.connect() as conn:

        result = conn.exec_driver_sql("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
            AND table_name IN ('documents', 'document_chunks')
            ORDER BY table_name;
        """)

        print("Neon database tables:")

        tables = [row[0] for row in result.fetchall()]

        for table in tables:
            print(table)

        if "documents" in tables and "document_chunks" in tables:
            print("\nSUCCESS: Both required tables exist!")
        else:
            print("\nWARNING: One or more required tables are missing.")

except Exception as error:
    print("Database verification failed.")
    print(type(error).__name__, str(error))
