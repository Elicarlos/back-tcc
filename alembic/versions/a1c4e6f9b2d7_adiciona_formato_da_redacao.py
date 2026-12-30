"""Adiciona formato da redacao (enem ou concurso)

Revision ID: a1c4e6f9b2d7
Revises: 52e72a07d4ce
Create Date: 2026-12-30 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1c4e6f9b2d7'
down_revision: Union[str, None] = '52e72a07d4ce'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('essays', sa.Column('format', sa.String(), nullable=False, server_default='enem'))


def downgrade() -> None:
    op.drop_column('essays', 'format')
