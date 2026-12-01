from __future__ import annotations

from pathlib import Path
from typing import Any

import aiosqlite


class TicketDatabase:
    """Small async SQLite repository; each operation uses its own connection."""

    def __init__(self, path: str) -> None:
        self.path = path

    async def initialize(self) -> None:
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(self.path) as db:
            await db.execute("PRAGMA journal_mode=WAL")
            await db.execute("PRAGMA foreign_keys=ON")
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS tickets (
                    ticket_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    channel_id INTEGER NOT NULL UNIQUE,
                    creator_id INTEGER NOT NULL,
                    category_key TEXT NOT NULL,
                    category_name TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('open', 'closed')),
                    claimed_by INTEGER,
                    created_at TEXT NOT NULL,
                    closed_at TEXT,
                    transcript_path TEXT
                )
                """
            )
            await db.execute(
                "CREATE INDEX IF NOT EXISTS idx_tickets_creator_status "
                "ON tickets(guild_id, creator_id, status)"
            )
            await db.execute(
                """CREATE TABLE IF NOT EXISTS ticket_panels (
                    guild_id INTEGER PRIMARY KEY,
                    channel_id INTEGER NOT NULL,
                    message_id INTEGER NOT NULL
                )"""
            )
            await db.commit()

    async def create_ticket(
        self,
        *,
        guild_id: int,
        channel_id: int,
        creator_id: int,
        category_key: str,
        category_name: str,
        created_at: str,
        max_open: int,
    ) -> int:
        async with aiosqlite.connect(self.path) as db:
            await db.execute("BEGIN IMMEDIATE")
            cursor = await db.execute(
                "SELECT COUNT(*) FROM tickets WHERE guild_id=? AND creator_id=? AND status='open'",
                (guild_id, creator_id),
            )
            count = (await cursor.fetchone())[0]
            if count >= max_open:
                await db.rollback()
                raise ValueError("open_ticket_limit")
            cursor = await db.execute(
                """INSERT INTO tickets
                   (guild_id, channel_id, creator_id, category_key, category_name, status, created_at)
                   VALUES (?, ?, ?, ?, ?, 'open', ?)""",
                (guild_id, channel_id, creator_id, category_key, category_name, created_at),
            )
            ticket_id = cursor.lastrowid
            await db.commit()
            if ticket_id is None:
                raise RuntimeError("SQLite did not return a ticket ID.")
            return ticket_id

    async def get_ticket(self, channel_id: int) -> dict[str, Any] | None:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM tickets WHERE channel_id=?", (channel_id,))
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def delete_unstarted_ticket(self, channel_id: int) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "DELETE FROM tickets WHERE channel_id=? AND status='open' AND claimed_by IS NULL",
                (channel_id,),
            )
            await db.commit()

    async def get_panel(self, guild_id: int) -> tuple[int, int] | None:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "SELECT channel_id, message_id FROM ticket_panels WHERE guild_id=?", (guild_id,)
            )
            return await cursor.fetchone()

    async def save_panel(self, guild_id: int, channel_id: int, message_id: int) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """INSERT INTO ticket_panels(guild_id, channel_id, message_id) VALUES (?, ?, ?)
                   ON CONFLICT(guild_id) DO UPDATE SET channel_id=excluded.channel_id,
                   message_id=excluded.message_id""",
                (guild_id, channel_id, message_id),
            )
            await db.commit()

    async def claim(self, channel_id: int, user_id: int) -> bool:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "UPDATE tickets SET claimed_by=? WHERE channel_id=? AND status='open' AND claimed_by IS NULL",
                (user_id, channel_id),
            )
            await db.commit()
            return cursor.rowcount == 1

    async def unclaim(self, channel_id: int, user_id: int, *, admin: bool = False) -> bool:
        async with aiosqlite.connect(self.path) as db:
            query = "UPDATE tickets SET claimed_by=NULL WHERE channel_id=? AND status='open' AND claimed_by IS NOT NULL"
            params: tuple[int, ...] = (channel_id,)
            if not admin:
                query += " AND claimed_by=?"
                params = (channel_id, user_id)
            cursor = await db.execute(query, params)
            await db.commit()
            return cursor.rowcount == 1

    async def close_ticket(self, channel_id: int, closed_at: str, transcript_path: str) -> bool:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                """UPDATE tickets SET status='closed', closed_at=?, transcript_path=?
                   WHERE channel_id=? AND status='open'""",
                (closed_at, transcript_path, channel_id),
            )
            await db.commit()
            return cursor.rowcount == 1

    async def reopen_ticket(self, channel_id: int) -> bool:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "UPDATE tickets SET status='open', closed_at=NULL WHERE channel_id=? AND status='closed'",
                (channel_id,),
            )
            await db.commit()
            return cursor.rowcount == 1

    async def save_transcript(self, channel_id: int, transcript_path: str) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "UPDATE tickets SET transcript_path=? WHERE channel_id=?",
                (transcript_path, channel_id),
            )
            await db.commit()

    async def statistics(self, guild_id: int) -> dict[str, int]:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                """SELECT COUNT(*) AS total,
                          SUM(CASE WHEN status='open' THEN 1 ELSE 0 END) AS open,
                          SUM(CASE WHEN status='closed' THEN 1 ELSE 0 END) AS closed
                   FROM tickets WHERE guild_id=?""",
                (guild_id,),
            )
            row = await cursor.fetchone()
            return {"total": row[0] or 0, "open": row[1] or 0, "closed": row[2] or 0}
