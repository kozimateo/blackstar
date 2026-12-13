"""Shield tools: link_share, scam_stat

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None
JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade():
    op.create_table("link_share", sa.Column("id", sa.String(16), primary_key=True),
                    sa.Column("created_at", sa.DateTime(), nullable=False), sa.Column("result", JSON, nullable=False))
    op.create_index("ix_link_share_created_at", "link_share", ["created_at"])
    op.create_table("scam_stat", sa.Column("id", sa.Integer(), primary_key=True),
                    sa.Column("day", sa.Date(), nullable=False), sa.Column("country", sa.String(2), nullable=False),
                    sa.Column("scam_type", sa.String(24), nullable=False), sa.Column("brand", sa.String(60), nullable=False),
                    sa.Column("count", sa.Integer(), nullable=False),
                    sa.UniqueConstraint("day", "country", "scam_type", "brand", name="uq_scam_stat"))
    op.create_index("ix_scam_stat_day", "scam_stat", ["day"])


def downgrade():
    op.drop_table("scam_stat")
    op.drop_table("link_share")
