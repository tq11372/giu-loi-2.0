"""Initial multi-tenant schema for verification_runs, regression_test_cases & ci_gate_audit_logs.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-11-30 07:25:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "verification_runs",
        sa.Column("run_id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False, server_default="default"),
        sa.Column("campaign_id", sa.String(length=80), nullable=False),
        sa.Column("created_at_iso", sa.String(length=40), nullable=False),
        sa.Column("is_equivalent", sa.Boolean(), nullable=False),
        sa.Column("risk_type", sa.String(length=40), nullable=False),
        sa.Column("solve_time_ms", sa.Float(), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
    )
    op.create_index("ix_verification_runs_tenant_id", "verification_runs", ["tenant_id"])
    op.create_index("ix_verification_runs_campaign_id", "verification_runs", ["campaign_id"])

    op.create_table(
        "regression_test_cases",
        sa.Column("test_id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False, server_default="default"),
        sa.Column("campaign_id", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("source_direction", sa.String(length=40), nullable=False),
        sa.Column("created_at_iso", sa.String(length=40), nullable=False),
        sa.Column("customer_json", sa.Text(), nullable=False),
        sa.Column("transactions_json", sa.Text(), nullable=False),
        sa.Column("expected_final_reward_vnd", sa.Integer(), nullable=False),
    )
    op.create_index("ix_regression_test_cases_tenant_id", "regression_test_cases", ["tenant_id"])
    op.create_index(
        "ix_regression_test_cases_campaign_id", "regression_test_cases", ["campaign_id"]
    )

    op.create_table(
        "ci_gate_audit_logs",
        sa.Column("audit_id", sa.String(length=36), primary_key=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=False, server_default="default"),
        sa.Column("campaign_id", sa.String(length=80), nullable=False),
        sa.Column("created_at_iso", sa.String(length=40), nullable=False),
        sa.Column("gate_decision", sa.String(length=30), nullable=False),
        sa.Column("promise_spec_hash", sa.String(length=24), nullable=False),
        sa.Column("config_spec_hash", sa.String(length=24), nullable=False),
        sa.Column(
            "acknowledged_unmodeled", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column("reviewer_id", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("reason_vi", sa.Text(), nullable=False),
    )
    op.create_index("ix_ci_gate_audit_logs_tenant_id", "ci_gate_audit_logs", ["tenant_id"])
    op.create_index("ix_ci_gate_audit_logs_campaign_id", "ci_gate_audit_logs", ["campaign_id"])


def downgrade() -> None:
    op.drop_table("ci_gate_audit_logs")
    op.drop_table("regression_test_cases")
    op.drop_table("verification_runs")
