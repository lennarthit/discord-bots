from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from database.models.base import Base


class WorkCooldown(Base):
    """Persist the latest successful work action per member and guild."""

    __tablename__ = "work_cooldowns"
    __table_args__ = (UniqueConstraint("discord_id", "guild_id", name="uq_work_user_guild"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    discord_id: Mapped[str] = mapped_column(
        String(20), ForeignKey("users.discord_id", ondelete="CASCADE"), nullable=False
    )
    guild_id: Mapped[str] = mapped_column(String(20), nullable=False)
    last_claim_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    interaction_id: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
