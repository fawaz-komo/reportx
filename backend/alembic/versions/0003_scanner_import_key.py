"""scanner imports: findings.import_key

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-16 14:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('findings', schema=None) as batch_op:
        batch_op.add_column(sa.Column('import_key', sa.String(length=200), nullable=True))
        batch_op.create_unique_constraint('uq_findings_assessment_import_key', ['assessment_id', 'import_key'])


def downgrade() -> None:
    with op.batch_alter_table('findings', schema=None) as batch_op:
        batch_op.drop_constraint('uq_findings_assessment_import_key', type_='unique')
        batch_op.drop_column('import_key')
