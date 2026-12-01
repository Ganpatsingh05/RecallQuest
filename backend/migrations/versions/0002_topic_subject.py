"""Assign each topic to a subject."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("topics", sa.Column("subject", sa.String(20), nullable=False, server_default="python"))
    op.create_index("ix_topics_subject", "topics", ["subject"])


def downgrade():
    op.drop_index("ix_topics_subject", table_name="topics")
    op.drop_column("topics", "subject")
