import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from database.models import Base, Transaction, User, Wallet


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as db_session:
        yield db_session
    await engine.dispose()


@pytest.mark.asyncio
async def test_user_wallet_creation_and_fire_coin_balance(session):
    user = User(discord_id="12345678901234567", username="ForgeMember")
    user.wallet = Wallet(balance=125, total_earned=125)
    session.add(user)
    await session.commit()

    wallet = await session.get(Wallet, user.discord_id)
    assert wallet is not None
    assert wallet.balance == 125
    assert wallet.total_earned == 125


@pytest.mark.asyncio
async def test_wallet_rejects_negative_balance(session):
    session.add(User(discord_id="12345678901234567", wallet=Wallet(balance=-1)))
    with pytest.raises(IntegrityError):
        await session.commit()


@pytest.mark.asyncio
async def test_transaction_idempotency_key_is_unique(session):
    user = User(discord_id="12345678901234567", wallet=Wallet())
    session.add(user)
    await session.flush()
    session.add_all(
        [
            Transaction(idempotency_key="request-1", discord_id=user.discord_id, amount=10, kind="foundation-test"),
            Transaction(idempotency_key="request-1", discord_id=user.discord_id, amount=10, kind="foundation-test"),
        ]
    )
    with pytest.raises(IntegrityError):
        await session.commit()


def test_currency_is_fire_coins_in_documentation():
    from pathlib import Path

    readme = Path(__file__).parents[1].joinpath("README.md").read_text(encoding="utf-8")
    assert "Fire Coins" in readme
