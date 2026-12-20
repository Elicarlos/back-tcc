"""Adiciona marcacoes do professor na redacao

Revision ID: f3b6c8d0a4e9
Revises: e7a2b5c9f1d3
Create Date: 2026-12-20 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f3b6c8d0a4e9'
down_revision: Union[str, None] = 'e7a2b5c9f1d3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('essays', sa.Column('teacher_marks', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('essays', 'teacher_marks')
