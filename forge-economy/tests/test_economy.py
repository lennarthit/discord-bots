import asyncio
from datetime import date, datetime, timedelta, timezone

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from database.models import Base, DailyReward, Transaction, User, Wallet, WorkCooldown
from services.economy_service import (
    AlreadyClaimed,
    CooldownActive,
    claim_daily,
    claim_work,
    daily_leaderboard,
    ensure_account,
    get_balance,
    leaderboard,
    transaction_history,
)


@pytest_asyncio.fixture
async def factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    yield session_factory
    await engine.dispose()


@pytest.mark.asyncio
async def test_user_wallet_account_initializes_once(factory):
    async with factory() as session:
        first = await ensure_account(session, "12345678901234567", "ForgeMember")
        second = await ensure_account(session, "12345678901234567", "UpdatedName")
        assert first.discord_id == second.discord_id
        assert second.balance == 0
        assert second.total_earned == 0
        user = await session.get(User, "12345678901234567")
        assert user.username == "UpdatedName"


@pytest.mark.asyncio
async def test_invalid_discord_id_rejected(factory):
    async with factory() as session:
        with pytest.raises(ValueError):
            await ensure_account(session, "not-an-id")


@pytest.mark.asyncio
async def test_wallet_rejects_negative_balance(factory):
    async with factory() as session:
        session.add(User(discord_id="12345678901234567", wallet=Wallet(balance=-1)))
        with pytest.raises(IntegrityError):
            await session.commit()


@pytest.mark.asyncio
async def test_work_reward_persists_balance_ledger_and_cooldown(factory):
    async with factory() as session:
        reward, _ = await claim_work(
            session, discord_id="12345678901234567", username="FireMember", guild_id="10",
            interaction_id="10001", now=datetime(2026, 1, 1, tzinfo=timezone.utc), amount=75,
        )
        assert reward == 75
        wallet = await session.get(Wallet, "12345678901234567")
        assert wallet.balance == 75
        assert wallet.total_earned == 75
        claim = await session.scalar(select(WorkCooldown))
        assert claim is not None
        record = await session.scalar(select(Transaction).where(Transaction.kind == "work"))
        assert record.amount == 75


@pytest.mark.asyncio
async def test_work_cooldown_survives_new_session(factory):
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    async with factory() as session:
        await claim_work(session, discord_id="12345678901234567", username="member", guild_id="10", interaction_id="20001", now=now, amount=50)
    async with factory() as session:
        with pytest.raises(CooldownActive):
            await claim_work(session, discord_id="12345678901234567", username="member", guild_id="10", interaction_id="20002", now=now + timedelta(seconds=2), amount=50)


@pytest.mark.asyncio
async def test_daily_streak_and_daily_duplicate_claim(factory):
    first_day = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    async with factory() as session:
        first, streak, _ = await claim_daily(session, discord_id="12345678901234567", username="member", guild_id="10", interaction_id="30001", now=first_day)
        assert first >= 250
        assert streak == 1
    async with factory() as session:
        with pytest.raises(AlreadyClaimed):
            await claim_daily(session, discord_id="12345678901234567", username="member", guild_id="10", interaction_id="30002", now=first_day + timedelta(hours=5))
    async with factory() as session:
        amount, streak, _ = await claim_daily(session, discord_id="12345678901234567", username="member", guild_id="10", interaction_id="30003", now=first_day + timedelta(days=1))
        assert streak == 2
        assert amount > first


@pytest.mark.asyncio
async def test_missed_day_resets_daily_streak(factory):
    first_day = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    async with factory() as session:
        await claim_daily(session, discord_id="12345678901234567", username="member", guild_id="10", interaction_id="40001", now=first_day)
    async with factory() as session:
        _, streak, _ = await claim_daily(session, discord_id="12345678901234567", username="member", guild_id="10", interaction_id="40002", now=first_day + timedelta(days=2))
        assert streak == 1


@pytest.mark.asyncio
async def test_balance_leaderboard_and_transaction_history(factory):
    async with factory() as session:
        wallet = await get_balance(session, "12345678901234567", "member")
        assert wallet.balance == 0
        await claim_work(session, discord_id="12345678901234567", username="member", guild_id="10", interaction_id="50001", now=datetime(2026, 1, 1, tzinfo=timezone.utc), amount=80)
        rows = await leaderboard(session)
        history = await transaction_history(session, "12345678901234567")
        assert rows[0][1].balance == 80
        assert len(history) == 1
        assert history[0].kind == "work"


@pytest.mark.asyncio
async def test_daily_leaderboard(factory):
    async with factory() as session:
        await claim_daily(session, discord_id="12345678901234567", username="member", guild_id="10", interaction_id="60001", now=datetime(2026, 1, 1, tzinfo=timezone.utc))
        rows = await daily_leaderboard(session)
        assert rows == [("12345678901234567", 1)]
