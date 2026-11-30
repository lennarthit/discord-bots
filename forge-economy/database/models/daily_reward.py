from datetime import date

from sqlalchemy import Date, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from database.models.base import Base


class DailyReward(Base):
    """Current daily claim date and streak for one member in one guild."""

    __tablename__ = "daily_rewards"
    __table_args__ = (UniqueConstraint("discord_id", "guild_id", name="uq_daily_user_guild"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    discord_id: Mapped[str] = mapped_column(
        String(20), ForeignKey("users.discord_id", ondelete="CASCADE"), nullable=False
    )
    guild_id: Mapped[str] = mapped_column(String(20), nullable=False)
    last_claim_date: Mapped[date] = mapped_column(Date, nullable=False)
    streak: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[date] = mapped_column(Date, nullable=False)
