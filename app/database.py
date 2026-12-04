from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import DATABASE_URL

# SQLite: the whole database is one file (e.g. data/chat.db). Make sure its folder exists.
if DATABASE_URL.startswith("sqlite:///"):
    Path(DATABASE_URL.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,  # check a pooled connection is still alive before using it
    # FastAPI runs requests on several threads; allow a SQLite connection to be used by any of them
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
)

if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def _sqlite_settings(connection, _record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")    # enforce ON DELETE CASCADE like other databases
        cursor.execute("PRAGMA journal_mode=WAL")   # readers don't block the writer
        cursor.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    """FastAPI dependency: one DB session per HTTP request, always closed afterwards."""
    with SessionLocal() as db:
        yield db
