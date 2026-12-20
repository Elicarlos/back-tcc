"""Adiciona codigo de convite na turma

Revision ID: e7a2b5c9f1d3
Revises: d4f1a9c3e2b7
Create Date: 2026-12-19 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e7a2b5c9f1d3'
down_revision: Union[str, None] = 'd4f1a9c3e2b7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('classrooms', sa.Column('invite_code', sa.String(), nullable=True))
    op.create_index(op.f('ix_classrooms_invite_code'), 'classrooms', ['invite_code'], unique=True)


def downgrade() -> None:
    op.drop_index(op.f('ix_classrooms_invite_code'), table_name='classrooms')
    op.drop_column('classrooms', 'invite_code')
