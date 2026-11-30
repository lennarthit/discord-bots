from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from database.models.base import Base, TimestampMixin


class GuildSettings(TimestampMixin, Base):
    __tablename__ = "guild_settings"

    guild_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Europe/Berlin", server_default="Europe/Berlin")
    audit_log_channel_id: Mapped[str | None] = mapped_column(String(20), nullable=True)
