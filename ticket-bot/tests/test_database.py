from __future__ import annotations

import asyncio

import pytest

from database.database import TicketDatabase


@pytest.mark.asyncio
async def test_ticket_persistence_claim_close_and_reopen(tmp_path):
    path = str(tmp_path / "nested" / "tickets.sqlite3")
    db = TicketDatabase(path)
    await db.initialize()
    ticket_id = await db.create_ticket(
        guild_id=1,
        channel_id=101,
        creator_id=202,
        category_key="general",
        category_name="General",
        created_at="2026-01-01T00:00:00+00:00",
        max_open=1,
    )
    assert ticket_id == 1
    assert await db.claim(101, 303)
    assert not await db.claim(101, 404)

    reconnected = TicketDatabase(path)
    assert (await reconnected.get_ticket(101))["claimed_by"] == 303
    assert await reconnected.close_ticket(101, "2026-01-01T01:00:00+00:00", "/transcript.html")
    assert await reconnected.statistics(1) == {"total": 1, "open": 0, "closed": 1}
    assert await reconnected.reopen_ticket(101)
    ticket = await reconnected.get_ticket(101)
    assert ticket["status"] == "open"
    assert ticket["transcript_path"] == "/transcript.html"


@pytest.mark.asyncio
async def test_open_ticket_limit_is_enforced_transactionally(tmp_path):
    db = TicketDatabase(str(tmp_path / "tickets.sqlite3"))
    await db.initialize()
    values = dict(
        guild_id=1, creator_id=202, category_key="general", category_name="General",
        created_at="2026-01-01T00:00:00+00:00", max_open=1,
    )
    await db.create_ticket(channel_id=101, **values)
    with pytest.raises(ValueError, match="open_ticket_limit"):
        await db.create_ticket(channel_id=102, **values)


@pytest.mark.asyncio
async def test_unclaim_is_limited_to_claiming_staff_unless_admin(tmp_path):
    db = TicketDatabase(str(tmp_path / "tickets.sqlite3"))
    await db.initialize()
    await db.create_ticket(
        guild_id=1, channel_id=101, creator_id=202, category_key="general",
        category_name="General", created_at="now", max_open=1,
    )
    await db.claim(101, 303)
    assert not await db.unclaim(101, 404)
    assert await db.unclaim(101, 404, admin=True)


@pytest.mark.asyncio
async def test_concurrent_ticket_creation_cannot_bypass_user_limit(tmp_path):
    db = TicketDatabase(str(tmp_path / "tickets.sqlite3"))
    await db.initialize()

    async def create(channel_id: int):
        return await db.create_ticket(
            guild_id=1,
            channel_id=channel_id,
            creator_id=202,
            category_key="general",
            category_name="General",
            created_at="now",
            max_open=1,
        )

    outcomes = await asyncio.gather(create(101), create(102), return_exceptions=True)
    assert sum(isinstance(outcome, int) for outcome in outcomes) == 1
    assert sum(isinstance(outcome, ValueError) for outcome in outcomes) == 1
