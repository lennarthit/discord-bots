"""Phase 2 reward settings and persistent claim state."""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_rewards"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "work_cooldowns",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("discord_id", sa.String(length=20), nullable=False),
        sa.Column("guild_id", sa.String(length=20), nullable=False),
        sa.Column("last_claim_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("interaction_id", sa.String(length=30), nullable=False),
        sa.ForeignKeyConstraint(["discord_id"], ["users.discord_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("discord_id", "guild_id", name="uq_work_user_guild"),
        sa.UniqueConstraint("interaction_id"),
    )
    op.create_index("ix_work_cooldowns_user_guild", "work_cooldowns", ["discord_id", "guild_id"])
    op.create_table(
        "daily_rewards",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("discord_id", sa.String(length=20), nullable=False),
        sa.Column("guild_id", sa.String(length=20), nullable=False),
        sa.Column("last_claim_date", sa.Date(), nullable=False),
        sa.Column("streak", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.Date(), nullable=False),
        sa.ForeignKeyConstraint(["discord_id"], ["users.discord_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("discord_id", "guild_id", name="uq_daily_user_guild"),
    )
    op.create_index("ix_daily_rewards_user_guild", "daily_rewards", ["discord_id", "guild_id"])


def downgrade() -> None:
    op.drop_index("ix_daily_rewards_user_guild", table_name="daily_rewards")
    op.drop_table("daily_rewards")
    op.drop_index("ix_work_cooldowns_user_guild", table_name="work_cooldowns")
    op.drop_table("work_cooldowns")
