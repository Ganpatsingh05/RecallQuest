"""store game details and misconception tags on review events"""

from alembic import op
import sqlalchemy as sa


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('review_events', sa.Column('details', sa.JSON(), nullable=True))


def downgrade():
    with op.batch_alter_table('review_events') as batch:
        batch.drop_column('details')
