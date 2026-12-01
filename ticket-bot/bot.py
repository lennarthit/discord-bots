from __future__ import annotations

import asyncio
import logging

import discord
from discord.ext import commands

from database.database import TicketDatabase
from utils.config import BotConfig
from views.ticket_controls import TicketControls
from views.ticket_panel import TicketPanel

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("ticket_bot")


class TicketBot(commands.Bot):
    def __init__(self, config: BotConfig, database: TicketDatabase) -> None:
        intents = discord.Intents.none()
        intents.guilds = True
        intents.members = True
        intents.message_content = True
        super().__init__(command_prefix=commands.when_mentioned, intents=intents)
        self.config = config
        self.database = database

    async def setup_hook(self) -> None:
        await self.database.initialize()
        await self.load_extension("cogs.tickets")
        self.add_view(TicketControls())
        self.add_view(TicketPanel(self.config))
        if self.config.guild_id:
            guild = discord.Object(id=self.config.guild_id)
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
        else:
            synced = await self.tree.sync()
        logger.info("Synced %d ticket application commands", len(synced))

    async def on_ready(self) -> None:
        logger.info("Connected as %s", self.user)


async def main() -> None:
    config = BotConfig.load()
    if not config.token:
        raise RuntimeError("Set DISCORD_TOKEN in the environment or .env file.")
    bot = TicketBot(config, TicketDatabase(config.database_path))
    async with bot:
        await bot.start(config.token)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Shutdown requested")
