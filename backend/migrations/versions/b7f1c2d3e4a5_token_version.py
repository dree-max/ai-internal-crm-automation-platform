"""retire tokens on password change

Revision ID: b7f1c2d3e4a5
Revises: 6bac0ae5a32a
Create Date: 2026-12-21 10:00:00.000000

Adds ``users.token_version``. Tokens carry a ``tv`` claim; bumping the column
invalidates every token issued before the change (password change, admin reset,
deactivation).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b7f1c2d3e4a5'
down_revision: Union[str, Sequence[str], None] = '6bac0ae5a32a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('token_version', sa.Integer(), nullable=False, server_default='0')
        )


def downgrade() -> None:
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('token_version')
