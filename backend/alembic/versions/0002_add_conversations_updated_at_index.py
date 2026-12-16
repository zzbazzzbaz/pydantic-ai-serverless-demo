from collections.abc import Sequence

from alembic import op

revision: str = "0002_add_updated_at_index"
down_revision: str | None = "0001_create_conversations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_conversations_updated_at",
        "conversations",
        ["updated_at"],
        if_not_exists=True,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_conversations_updated_at",
        table_name="conversations",
        if_exists=True,
    )
