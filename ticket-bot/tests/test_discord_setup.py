from __future__ import annotations

import discord
import pytest

from bot import TicketBot
from database.database import TicketDatabase
from utils.config import BotConfig
from views.ticket_controls import ConfirmAction, TicketControls
from views.ticket_panel import CategoryConfirmView, TicketPanel


@pytest.mark.asyncio
async def test_commands_and_persistent_views_register_without_gateway(tmp_path):
    config = BotConfig.load("config.yaml")
    bot = TicketBot(config, TicketDatabase(str(tmp_path / "tickets.sqlite3")))
    try:
        await bot.load_extension("cogs.tickets")
        group = bot.tree.get_command("ticket")
        assert isinstance(group, discord.app_commands.Group)
        assert {command.name for command in group.commands} == {
            "setup", "close", "claim", "unclaim", "reopen", "add",
            "remove", "delete", "transcript", "stats", "config",
        }
        assert TicketControls().timeout is None
        assert TicketPanel(config).timeout is None
        assert ConfirmAction(1, lambda interaction: None).timeout == 60
        assert CategoryConfirmView("general").timeout == 120
    finally:
        await bot.close()
