"""SQLite database connection and initialisation for Nexus.

Uses SQLAlchemy 2.0 with a synchronous engine (SQLite is file-based and fast
for this workload). The :class:`Database` object owns the engine, a session
factory and a lightweight schema-version record.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from sqlalchemy import String, Text, create_engine, event, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    sessionmaker,
)

from core.permissions.approvals import ApprovalRecord, ApprovalStatus, redact_arguments
from core.sqlite import apply_pragmas

SCHEMA_VERSION = 2


class Base(DeclarativeBase):
    """Declarative base shared by all Nexus ORM models."""


class AppMeta(Base):
    """Key/value store for application-level metadata (e.g. schema version)."""

    __tablename__ = "app_meta"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)


class ApprovalRecordRow(Base):
    """Persisted approval request/decision (Phase 5).

    Arguments are stored redacted so credentials never reach the database.
    """

    __tablename__ = "approval_history"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tool_name: Mapped[str] = mapped_column(String(128), nullable=False)
    level: Mapped[str] = mapped_column(String(16), nullable=False, default="SAFE")
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="general")
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    arguments: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    run_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)
    resolved_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


def _row_to_record(row: ApprovalRecordRow) -> ApprovalRecord:
    return ApprovalRecord(
        id=row.id,
        tool_name=row.tool_name,
        level=row.level,
        reason=row.reason,
        category=row.category,
        arguments=json.loads(row.arguments or "{}"),
        run_id=row.run_id,
        status=ApprovalStatus(row.status),
        created_at=row.created_at,
        resolved_at=row.resolved_at,
        decided_by=row.decided_by,
        note=row.note,
    )


class SqliteApprovalHistory:
    """SQLite-backed :class:`~core.permissions.approvals.ApprovalHistory` sink."""

    def __init__(self, database: "Database") -> None:
        self.database = database

    def record(self, record: ApprovalRecord) -> None:
        self._upsert(record)

    def update(self, record: ApprovalRecord) -> None:
        self._upsert(record)

    def list(
        self, *, limit: int = 50, status: ApprovalStatus | None = None
    ) -> list[ApprovalRecord]:
        statement = select(ApprovalRecordRow).order_by(
            ApprovalRecordRow.created_at.desc()
        )
        if status is not None:
            statement = statement.where(ApprovalRecordRow.status == status.value)
        statement = statement.limit(max(1, limit))
        with self.database.session() as session:
            rows = session.execute(statement).scalars().all()
            return [_row_to_record(row) for row in rows]

    def _upsert(self, record: ApprovalRecord) -> None:
        with self.database.session() as session:
            session.merge(
                ApprovalRecordRow(
                    id=record.id,
                    tool_name=record.tool_name,
                    level=record.level,
                    category=record.category,
                    reason=record.reason,
                    arguments=json.dumps(redact_arguments(record.arguments)),
                    run_id=record.run_id,
                    status=record.status.value,
                    created_at=record.created_at,
                    resolved_at=record.resolved_at,
                    decided_by=record.decided_by,
                    note=record.note,
                )
            )


@event.listens_for(Engine, "connect")
def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:  # type: ignore[no-untyped-def]
    """Apply the shared Nexus SQLite PRAGMAs to every connection."""
    apply_pragmas(dbapi_connection)


class Database:
    """Owns the SQLite engine, sessions and schema lifecycle."""

    def __init__(self, db_path: Path | str, *, echo: bool = False) -> None:
        self.db_path = Path(db_path).resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._url = f"sqlite:///{self.db_path.as_posix()}"
        self.engine = create_engine(
            self._url,
            echo=echo,
            future=True,
            connect_args={"check_same_thread": False},
        )
        self._session_factory = sessionmaker(
            bind=self.engine,
            autoflush=False,
            expire_on_commit=False,
            future=True,
        )

    def initialize(self) -> None:
        """Create tables and upsert the metadata rows. Safe to run repeatedly."""
        Base.metadata.create_all(self.engine)
        values = {
            "schema_version": str(SCHEMA_VERSION),
            "last_initialized_at": datetime.now(timezone.utc).isoformat(),
        }
        with self.session() as session:
            for key, value in values.items():
                row = session.get(AppMeta, key)
                if row is None:
                    session.add(AppMeta(key=key, value=value))
                else:
                    row.value = value

    @contextmanager
    def session(self) -> Iterator[Session]:
        """Provide a transactional session (commit on success, rollback on error)."""
        session = self._session_factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def health_check(self) -> bool:
        """Return True if the database answers a trivial query."""
        try:
            with self.engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            return True
        except Exception:
            return False

    def schema_version(self) -> int | None:
        """Return the stored schema version, if initialised."""
        try:
            with self.session() as session:
                row = session.get(AppMeta, "schema_version")
                return int(row.value) if row else None
        except Exception:
            return None

    def dispose(self) -> None:
        """Dispose of the engine (called on application shutdown)."""
        self.engine.dispose()
