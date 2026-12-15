"""Per-researcher default settings.

Revision ID: 0003_user_settings
Revises: 0002_auth_ownership
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_user_settings"
down_revision = "0002_auth_ownership"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "user_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("preferences", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_user_settings_owner_id", "user_settings", ["owner_id"], unique=True)


def downgrade():
    op.drop_index("ix_user_settings_owner_id", table_name="user_settings")
    op.drop_table("user_settings")
