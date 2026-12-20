"""adiciona dono da turma

Revision ID: 52e72a07d4ce
Revises: 1058d8939b92
Create Date: 2026-12-20 18:35:26.769341

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '52e72a07d4ce'
down_revision: Union[str, None] = '1058d8939b92'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('classrooms', sa.Column('created_by', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True))

    # Backfill: hoje cada escola tem um único professor (quem criou a escola), então toda turma
    # existente é dele. Se uma escola tiver mais de um por algum motivo, pega o mais antigo.
    op.execute(
        """
        UPDATE classrooms
        SET created_by = (
            SELECT u.id FROM users u
            WHERE u.school_id = classrooms.school_id AND u.role = 'teacher'
            ORDER BY u.id ASC
            LIMIT 1
        )
        WHERE created_by IS NULL
        """
    )


def downgrade() -> None:
    op.drop_column('classrooms', 'created_by')
