"""SQLAlchemy 2.0 Persistence Layer for Permalinks & Regression Suites (`P3.1`).

Supports both PostgreSQL (`postgresql+pg8000://`, BSD-licensed driver) in cloud
deployments and local SQLite (`sqlite:///./giu_loi.db`) out of the box.
"""

from __future__ import annotations

import os
from collections.abc import Generator
from datetime import UTC, datetime

from sqlalchemy import Boolean, Float, Integer, String, Text, create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


def normalize_database_url(raw_url: str | None = None) -> str:
    """Normalize cloud `postgres://` / `postgresql://` URLs to BSD `postgresql+pg8000://`."""
    url = (raw_url or os.environ.get("DATABASE_URL") or "sqlite:///./giu_loi.db").strip()
    if url.startswith("postgres://"):
        return "postgresql+pg8000://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+pg8000://" + url[len("postgresql://") :]
    return url


class Base(DeclarativeBase):
    """Typed declarative base for SQLAlchemy 2.0."""


class VerificationRunRecord(Base):
    """Immutable snapshot of a verification run accessible via shareable permalink."""

    __tablename__ = "verification_runs"

    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    campaign_id: Mapped[str] = mapped_column(String(80), index=True)
    created_at_iso: Mapped[str] = mapped_column(String(40))
    is_equivalent: Mapped[bool] = mapped_column(Boolean)
    risk_type: Mapped[str] = mapped_column(String(40))
    solve_time_ms: Mapped[float] = mapped_column(Float)
    payload_json: Mapped[str] = mapped_column(Text)


class RegressionTestCaseRecord(Base):
    """Saved counterexample or golden test vector locked into a campaign's CI/CD suite."""

    __tablename__ = "regression_test_cases"

    test_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    campaign_id: Mapped[str] = mapped_column(String(80), index=True)
    title: Mapped[str] = mapped_column(String(200))
    source_direction: Mapped[str] = mapped_column(String(40))
    created_at_iso: Mapped[str] = mapped_column(String(40))
    customer_json: Mapped[str] = mapped_column(Text)
    transactions_json: Mapped[str] = mapped_column(Text)
    expected_final_reward_vnd: Mapped[int] = mapped_column(Integer)


class DatabaseManager:
    """Manages SQLAlchemy engine & session lifecycle cleanly for production & testing."""

    def __init__(self, database_url: str | None = None) -> None:
        self.url = normalize_database_url(database_url)
        connect_args: dict[str, object] = {}
        if self.url.startswith("sqlite"):
            connect_args["check_same_thread"] = False
        self.engine: Engine = create_engine(self.url, connect_args=connect_args, future=True)
        self._session_factory = sessionmaker(
            bind=self.engine, autoflush=False, autocommit=False, expire_on_commit=False
        )
        Base.metadata.create_all(self.engine)

    def session(self) -> Generator[Session]:
        db = self._session_factory()
        try:
            yield db
        finally:
            db.close()


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(UTC).isoformat()
