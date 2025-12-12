import os
import pytest
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine


def _make_db_url() -> str:
    """
    Supports either DATABASE_URL or PG* vars (same as your Streamlit app).
    """
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        return database_url

    pghost = os.getenv("PGHOST", "localhost")
    pgport = os.getenv("PGPORT", "5432")
    pgdatabase = os.getenv("PGDATABASE")
    pguser = os.getenv("PGUSER")
    pgpassword = os.getenv("PGPASSWORD")
    pgsslmode = os.getenv("PGSSLMODE", "require")

    if not all([pgdatabase, pguser, pgpassword]):
        raise RuntimeError(
            "Missing DB credentials. Set DATABASE_URL or PGDATABASE/PGUSER/PGPASSWORD (and PGHOST) in .env"
        )

    return (
        f"postgresql+psycopg2://{pguser}:{pgpassword}@{pghost}:{pgport}/{pgdatabase}"
        f"?sslmode={pgsslmode}"
    )


@pytest.fixture(scope="session")
def engine() -> Engine:
    # Loads .env in repo root by default
    load_dotenv()
    url = _make_db_url()
    return create_engine(url, pool_pre_ping=True)


@pytest.fixture()
def db_conn(engine: Engine):
    """
    Provides a connection inside a transaction that ALWAYS rolls back.
    This prevents tests from permanently modifying your class DB.
    """
    conn = engine.connect()
    trans = conn.begin()
    try:
        yield conn
    finally:
        trans.rollback()
        conn.close()
