import os
import time

from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

MYSQL_URL = os.getenv(
    "MYSQL_URL",
    "mysql+pymysql://root:root@mysql:3306/noah_webstore",
)

POSTGRES_URL = os.getenv(
    "POSTGRES_URL",
    "postgresql+psycopg2://postgres:postgres@postgres:5432/noah_finance",
)


def create_db_engine(db_url: str, name: str, retries: int = 30, delay: int = 2):
    last_error = None

    for attempt in range(1, retries + 1):
        try:
            engine = create_engine(db_url, pool_pre_ping=True)
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            print(f"[INFO] Connected to {name}", flush=True)
            return engine
        except OperationalError as exc:
            last_error = exc
            print(f"[WARN] Cannot connect to {name}. Attempt {attempt}/{retries}", flush=True)
            time.sleep(delay)

    raise RuntimeError(f"Cannot connect to {name}: {last_error}")


mysql_engine = create_db_engine(MYSQL_URL, "MySQL")
postgres_engine = create_db_engine(POSTGRES_URL, "PostgreSQL")
