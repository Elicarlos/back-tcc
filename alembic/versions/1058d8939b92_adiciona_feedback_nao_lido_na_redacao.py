"""adiciona feedback nao lido na redacao

Revision ID: 1058d8939b92
Revises: f3b6c8d0a4e9
Create Date: 2026-12-20 18:10:08.612308

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1058d8939b92'
down_revision: Union[str, None] = 'f3b6c8d0a4e9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'essays',
        sa.Column('teacher_feedback_unread', sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column('essays', 'teacher_feedback_unread')
