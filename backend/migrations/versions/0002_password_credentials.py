"""Add local password credentials without changing existing identities."""
from alembic import op
import sqlalchemy as sa
revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('password_credentials',
                    sa.Column('user_id', sa.String(64), sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
                    sa.Column('password_hash', sa.String(256), nullable=False))

def downgrade():
    op.drop_table('password_credentials')
