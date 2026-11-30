from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.models.base import Base, TimestampMixin


class User(TimestampMixin, Base):
    __tablename__ = "users"

    discord_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    username: Mapped[str | None] = mapped_column(String(100), nullable=True)
    wallet: Mapped["Wallet"] = relationship(back_populates="user", uselist=False)
