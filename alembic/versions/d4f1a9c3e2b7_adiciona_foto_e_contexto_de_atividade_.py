"""Adiciona foto e contexto de atividade na redacao

Revision ID: d4f1a9c3e2b7
Revises: b31518f4a4f0
Create Date: 2026-12-19 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd4f1a9c3e2b7'
down_revision: Union[str, None] = 'b31518f4a4f0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('essays', sa.Column('photo_url', sa.String(), nullable=True))
    op.add_column('essays', sa.Column('activity_context', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('essays', 'activity_context')
    op.drop_column('essays', 'photo_url')
