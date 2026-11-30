from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import case, select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database.models import DailyReward, Transaction, User, Wallet, WorkCooldown


class EconomyError(Exception):
    """Expected business-rule error safe to show to a member."""


class CooldownActive(EconomyError):
    def __init__(self, retry_at: datetime):
        self.retry_at = retry_at
        super().__init__("This reward is still on cooldown.")


class AlreadyClaimed(EconomyError):
    """The daily reward has already been claimed today."""


class DuplicateRequest(EconomyError):
    """The same Discord interaction has already been processed."""


async def ensure_account(session: AsyncSession, discord_id: str, username: str | None = None) -> Wallet:
    """Create a user's economy account and zero-balance wallet exactly once."""
    if not discord_id.isdecimal() or not 1 <= len(discord_id) <= 20:
        raise ValueError("Invalid Discord user ID.")
    async with session.begin():
        await session.execute(
            sqlite_insert(User)
            .values(discord_id=discord_id, username=username)
            .on_conflict_do_update(
                index_elements=[User.discord_id],
                set_={"username": username} if username else {"discord_id": discord_id},
            )
        )
        await session.execute(
            sqlite_insert(Wallet).values(discord_id=discord_id).on_conflict_do_nothing(
                index_elements=[Wallet.discord_id]
            )
        )
        wallet = await session.get(Wallet, discord_id)
        if wallet is None:
            raise RuntimeError("Wallet initialization failed.")
        await session.refresh(wallet)
        return wallet


async def get_balance(session: AsyncSession, discord_id: str, username: str | None = None) -> Wallet:
    return await ensure_account(session, discord_id, username)


async def transaction_history(session: AsyncSession, discord_id: str, limit: int = 10) -> list[Transaction]:
    if not 1 <= limit <= 25:
        raise ValueError("Transaction history limit must be from 1 to 25.")
    await ensure_account(session, discord_id)
    result = await session.scalars(
        select(Transaction)
        .where(Transaction.discord_id == discord_id)
        .order_by(Transaction.created_at.desc(), Transaction.id.desc())
        .limit(limit)
    )
    return list(result)


async def leaderboard(session: AsyncSession, limit: int = 10) -> list[tuple[User, Wallet]]:
    if not 1 <= limit <= 25:
        raise ValueError("Leaderboard limit must be from 1 to 25.")
    result = await session.execute(
        select(User, Wallet)
        .join(Wallet, Wallet.discord_id == User.discord_id)
        .order_by(Wallet.balance.desc(), User.discord_id.asc())
        .limit(limit)
    )
    return list(result.all())


async def _apply_reward(
    session: AsyncSession,
    *,
    discord_id: str,
    amount: int,
    kind: str,
    interaction_id: str,
    guild_id: str,
    reason: str,
) -> None:
    if amount <= 0:
        raise ValueError("Reward must be a positive number of Fire Coins.")
    key = f"{kind}:{interaction_id}"
    if len(key) > 100:
        raise ValueError("Invalid interaction ID.")
    existing = await session.scalar(select(Transaction.id).where(Transaction.idempotency_key == key))
    if existing is not None:
        raise DuplicateRequest("This request has already been processed.")
    await session.execute(
        sqlite_insert(User).values(discord_id=discord_id).on_conflict_do_nothing(
            index_elements=[User.discord_id]
        )
    )
    await session.execute(
        sqlite_insert(Wallet).values(discord_id=discord_id).on_conflict_do_nothing(
            index_elements=[Wallet.discord_id]
        )
    )
    await session.execute(
        sqlite_insert(Transaction).values(
            idempotency_key=key,
            discord_id=discord_id,
            amount=amount,
            kind=kind,
            reason=reason,
        )
    )
    await session.execute(
        update(Wallet)
        .where(Wallet.discord_id == discord_id)
        .values(balance=Wallet.balance + amount, total_earned=Wallet.total_earned + amount)
    )


def _guild_key(guild_id: str | None) -> str:
    return guild_id or "direct-message"


async def claim_work(
    session: AsyncSession,
    *,
    discord_id: str,
    username: str,
    guild_id: str | None,
    interaction_id: str,
    now: datetime | None = None,
    amount: int | None = None,
) -> tuple[int, datetime]:
    low, high = settings.work_min_reward, settings.work_max_reward
    if low > high:
        raise ValueError("WORK_MIN_REWARD cannot exceed WORK_MAX_REWARD.")
    from random import randint

    reward = amount if amount is not None else randint(low, high)
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    current = current.astimezone(timezone.utc)
    guild = _guild_key(guild_id)
    key = f"work:{interaction_id}"
    async with session.begin():
        if await session.scalar(select(Transaction.id).where(Transaction.idempotency_key == key)):
            raise DuplicateRequest("This request has already been processed.")
        await session.execute(
            sqlite_insert(User).values(discord_id=discord_id, username=username).on_conflict_do_update(
                index_elements=[User.discord_id], set_={"username": username}
            )
        )
        await session.execute(sqlite_insert(Wallet).values(discord_id=discord_id).on_conflict_do_nothing())
        cooldown_until = current - timedelta(seconds=settings.work_cooldown_seconds)
        claim = (
            sqlite_insert(WorkCooldown)
            .values(
                discord_id=discord_id,
                guild_id=guild,
                last_claim_at=current,
                interaction_id=interaction_id,
            )
            .on_conflict_do_update(
                index_elements=[WorkCooldown.discord_id, WorkCooldown.guild_id],
                set_={"last_claim_at": current, "interaction_id": interaction_id},
                where=WorkCooldown.last_claim_at <= cooldown_until,
            )
            .returning(WorkCooldown.id)
        )
        if await session.scalar(claim) is None:
            last_claim = await session.scalar(
                select(WorkCooldown.last_claim_at).where(
                    WorkCooldown.discord_id == discord_id, WorkCooldown.guild_id == guild
                )
            )
            if last_claim is not None and last_claim.tzinfo is None:
                last_claim = last_claim.replace(tzinfo=timezone.utc)
            raise CooldownActive(last_claim + timedelta(seconds=settings.work_cooldown_seconds))
        await _apply_reward(
            session,
            discord_id=discord_id,
            amount=reward,
            kind="work",
            interaction_id=interaction_id,
            guild_id=guild,
            reason="Work reward",
        )
    return reward, current + timedelta(seconds=settings.work_cooldown_seconds)


async def claim_daily(
    session: AsyncSession,
    *,
    discord_id: str,
    username: str,
    guild_id: str | None,
    interaction_id: str,
    now: datetime | None = None,
) -> tuple[int, int, date]:
    try:
        local_zone = ZoneInfo(settings.economy_timezone)
    except ZoneInfoNotFoundError as exc:
        raise ValueError("ECONOMY_TIMEZONE must be a valid IANA timezone.") from exc
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    today = current.astimezone(local_zone).date()
    yesterday = today - timedelta(days=1)
    guild = _guild_key(guild_id)
    key = f"daily:{interaction_id}"
    async with session.begin():
        if await session.scalar(select(Transaction.id).where(Transaction.idempotency_key == key)):
            raise DuplicateRequest("This request has already been processed.")
        await session.execute(
            sqlite_insert(User).values(discord_id=discord_id, username=username).on_conflict_do_update(
                index_elements=[User.discord_id], set_={"username": username}
            )
        )
        await session.execute(sqlite_insert(Wallet).values(discord_id=discord_id).on_conflict_do_nothing())
        next_streak = case(
            (DailyReward.last_claim_date == yesterday, DailyReward.streak + 1), else_=1
        )
        claim = (
            sqlite_insert(DailyReward)
            .values(
                discord_id=discord_id,
                guild_id=guild,
                last_claim_date=today,
                updated_at=today,
                streak=1,
            )
            .on_conflict_do_update(
                index_elements=[DailyReward.discord_id, DailyReward.guild_id],
                set_={"last_claim_date": today, "updated_at": today, "streak": next_streak},
                where=DailyReward.last_claim_date < today,
            )
            .returning(DailyReward.streak)
        )
        streak = await session.scalar(claim)
        if streak is None:
            raise AlreadyClaimed("You have already claimed your daily Fire Coins today.")
        bonus_days = min(max(streak - 1, 0), settings.daily_max_streak_bonus_days)
        amount = settings.daily_reward + bonus_days * settings.daily_streak_bonus
        await _apply_reward(
            session,
            discord_id=discord_id,
            amount=amount,
            kind="daily",
            interaction_id=interaction_id,
            guild_id=guild,
            reason=f"Daily reward (streak: {streak})",
        )
    return amount, streak, today


async def daily_leaderboard(session: AsyncSession, limit: int = 10) -> list[tuple[str, int]]:
    result = await session.execute(
        select(DailyReward.discord_id, DailyReward.streak)
        .order_by(DailyReward.streak.desc(), DailyReward.last_claim_date.desc())
        .limit(limit)
    )
    return list(result.all())
