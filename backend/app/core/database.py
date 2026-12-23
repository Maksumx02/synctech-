"""SQLAlchemy 2.0 Engine, Session Pool, dan Declarative Base."""

from __future__ import annotations

from collections.abc import Generator, Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import Engine, MetaData, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings

NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Declarative base tunggal untuk seluruh model ORM SynchTech."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def _attach_sqlite_pragmas(db_engine: Engine) -> None:
    """Aktifkan foreign key enforcement pada SQLite (untuk dev/test lokal)."""

    @event.listens_for(db_engine, "connect")
    def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def create_db_engine(database_url: str | None = None, *, echo: bool | None = None) -> Engine:
    """Bangun SQLAlchemy Engine hemat resource sesuai dialek & profil node."""
    url = database_url or settings.DATABASE_URL
    use_echo = settings.DB_ECHO if echo is None else echo

    if url.startswith("sqlite"):
        connect_args: dict[str, Any] = {"check_same_thread": False}
        kwargs: dict[str, Any] = {
            "echo": use_echo,
            "future": True,
            "connect_args": connect_args,
        }
        if ":memory:" in url or url.rstrip("/") == "sqlite://":
            kwargs["poolclass"] = StaticPool
        db_engine = create_engine(url, **kwargs)
        _attach_sqlite_pragmas(db_engine)
        return db_engine

    # PostgreSQL 16 (Master di Node 1 / Standby di Node 2)
    return create_engine(
        url,
        echo=use_echo,
        future=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_pre_ping=True,
        pool_recycle=1800,
    )


engine: Engine = create_db_engine()
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
    class_=Session,
    bind=engine,
)


def get_db() -> Generator[Session, None, None]:
    """Dependency FastAPI untuk siklus hidup sesi DB per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope(factory: sessionmaker[Session] | None = None) -> Iterator[Session]:
    """Context manager transaksi aman untuk script CLI, scheduler, dan seeder."""
    session_factory = factory or SessionLocal
    db = session_factory()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def ensure_sqlite_schema_upgrades(db_engine: Engine) -> None:
    """Migrasi ringan idempoten untuk SQLite dev.db (menambah kolom/tabel baru tanpa hapus data)."""
    if not str(db_engine.url).startswith("sqlite"):
        return
    with db_engine.begin() as conn:
        tables = {
            row[0]
            for row in conn.execute(
                text("SELECT name FROM sqlite_master WHERE type='table'")
            ).fetchall()
        }
        if "service_tickets" in tables:
            cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(service_tickets)")).fetchall()
            }
            if "estimated_due_at" not in cols:
                conn.execute(text("ALTER TABLE service_tickets ADD COLUMN estimated_due_at DATETIME"))
    Base.metadata.create_all(bind=db_engine)
