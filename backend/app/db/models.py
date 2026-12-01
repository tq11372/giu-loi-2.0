"""SQLAlchemy 2.0 Persistence Layer for Multi-Tenant Permalinks, Regressions & CI Audits.

Supports both PostgreSQL (`postgresql+pg8000://`, BSD-licensed driver) in cloud
deployments and local SQLite (`sqlite:///./giu_loi.db`) out of the box, alongside
official Alembic schema migrations (`backend/alembic/`).
"""

from __future__ import annotations

import os
import ssl
from collections.abc import Generator
from datetime import UTC, datetime

from sqlalchemy import Boolean, Float, Integer, String, Text, create_engine, event, inspect, text
from sqlalchemy.engine import Engine, make_url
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


def database_engine(raw_url: str) -> Engine:
    """Translate libpq-style TLS options into pg8000's verified SSL context."""
    url = make_url(normalize_database_url(raw_url))
    if url.drivername != "postgresql+pg8000":
        args = {"check_same_thread": False} if url.drivername.startswith("sqlite") else {}
        return create_engine(url, connect_args=args)
    sslmode = url.query.get("sslmode")
    binding = url.query.get("channel_binding")
    if sslmode not in (None, "require", "verify-ca", "verify-full", "disable"):
        raise ValueError("Unsupported PostgreSQL sslmode.")
    if binding not in (None, "prefer", "require"):
        raise ValueError("Unsupported PostgreSQL channel_binding.")
    if binding == "require" and sslmode == "disable":
        raise ValueError("Required channel binding needs TLS.")
    url = url.difference_update_query(["sslmode", "channel_binding"])
    tls: ssl.SSLContext | bool | None = None
    if sslmode == "disable":
        tls = False
    elif sslmode or binding == "require":
        tls = ssl.create_default_context()
    engine = create_engine(url, connect_args={"ssl_context": tls}, pool_pre_ping=True)
    if binding == "require":

        @event.listens_for(engine, "connect")
        def require_channel_binding(connection: object, _record: object) -> None:
            auth = getattr(connection, "auth", None)
            if not str(getattr(auth, "mechanism_name", "")).endswith("-PLUS"):
                raise ConnectionError(
                    "PostgreSQL did not negotiate required SCRAM channel binding."
                )

    return engine


class CompiledPolicyCacheRecord(Base):
    """Validated, successful live translations scoped to a tenant and compiler version."""

    __tablename__ = "compiled_policy_cache"

    cache_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    provider: Mapped[str] = mapped_column(String(200))
    payload_json: Mapped[str] = mapped_column(Text)


class VerificationRunRecord(Base):
    """Immutable snapshot of a verification run accessible via tenant-scoped permalink."""

    __tablename__ = "verification_runs"

    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True, default="default")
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
    tenant_id: Mapped[str] = mapped_column(String(64), index=True, default="default")
    campaign_id: Mapped[str] = mapped_column(String(80), index=True)
    title: Mapped[str] = mapped_column(String(200))
    source_direction: Mapped[str] = mapped_column(String(40))
    created_at_iso: Mapped[str] = mapped_column(String(40))
    customer_json: Mapped[str] = mapped_column(Text)
    transactions_json: Mapped[str] = mapped_column(Text)
    expected_final_reward_vnd: Mapped[int] = mapped_column(Integer)


class CiGateAuditRecord(Base):
    """Immutable audit trail for every Pre-Publish CI/CD Gate decision & manual sign-off."""

    __tablename__ = "ci_gate_audit_logs"

    audit_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True, default="default")
    campaign_id: Mapped[str] = mapped_column(String(80), index=True)
    created_at_iso: Mapped[str] = mapped_column(String(40))
    gate_decision: Mapped[str] = mapped_column(String(30))
    promise_spec_hash: Mapped[str] = mapped_column(String(24))
    config_spec_hash: Mapped[str] = mapped_column(String(24))
    acknowledged_unmodeled: Mapped[bool] = mapped_column(Boolean, default=False)
    reviewer_id: Mapped[str] = mapped_column(String(120), default="")
    reason_vi: Mapped[str] = mapped_column(Text)


def _ensure_tenant_columns_migrated(engine: Engine) -> None:
    """Safely backfill `tenant_id` column on pre-existing dev databases before Alembic runs."""
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    for tbl in ("verification_runs", "regression_test_cases", "ci_gate_audit_logs"):
        if tbl in tables:
            cols = {c["name"] for c in insp.get_columns(tbl)}
            if "tenant_id" not in cols:
                with engine.begin() as conn:
                    conn.execute(
                        text(
                            f"ALTER TABLE {tbl} ADD COLUMN tenant_id "
                            "VARCHAR(64) NOT NULL DEFAULT 'default'"
                        )
                    )


class DatabaseManager:
    """Manages SQLAlchemy engine & session lifecycle cleanly for production & testing."""

    def __init__(self, database_url: str | None = None) -> None:
        self.url = normalize_database_url(database_url)
        self.engine = database_engine(self.url)
        self._session_factory = sessionmaker(
            bind=self.engine, autoflush=False, autocommit=False, expire_on_commit=False
        )
        Base.metadata.create_all(self.engine)
        _ensure_tenant_columns_migrated(self.engine)

    def session(self) -> Generator[Session]:
        db = self._session_factory()
        try:
            yield db
        finally:
            db.close()


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(UTC).isoformat()
