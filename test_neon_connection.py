
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, URL, text

# Load environment variables
load_dotenv()

# Read Neon cloud credentials
required_variables = [
    "CLOUD_DB_HOST",
    "CLOUD_DB_PORT",
    "CLOUD_DB_NAME",
    "CLOUD_DB_USER",
    "CLOUD_DB_PASSWORD"
]

missing = [
    name for name in required_variables
    if not os.getenv(name)
]

if missing:
    raise RuntimeError(
        "Missing cloud variables: " + ", ".join(missing)
    )

# Build Neon connection URL
database_url = URL.create(
    drivername="postgresql+psycopg",
    username=os.getenv("CLOUD_DB_USER"),
    password=os.getenv("CLOUD_DB_PASSWORD"),
    host=os.getenv("CLOUD_DB_HOST"),
    port=int(os.getenv("CLOUD_DB_PORT", "5432")),
    database=os.getenv("CLOUD_DB_NAME"),
    query={"sslmode": "require"}
)

engine = create_engine(
    database_url,
    pool_pre_ping=True,
    connect_args={"connect_timeout": 15}
)

try:
    with engine.connect() as connection:

        result = connection.execute(
            text("""
                SELECT
                    current_database(),
                    current_user,
                    version()
            """)
        )

        database, user, version = result.fetchone()

        print("Neon connection successful!")
        print("Database:", database)
        print("User:", user)
        print("PostgreSQL:", version.split(",")[0])

        vector_result = connection.execute(
            text("""
                SELECT extversion
                FROM pg_extension
                WHERE extname = 'vector'
            """)
        ).scalar()

        if vector_result:
            print("pgvector version:", vector_result)
        else:
            print("pgvector extension not found!")

except Exception:
    print("Neon connection failed. Check your cloud settings.")
    raise

finally:
    engine.dispose()
