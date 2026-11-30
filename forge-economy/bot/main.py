import asyncio
import logging
import os
import time

import discord
from discord.ext import commands

from config import settings


logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("forge_economy.bot")


class ForgeEconomyBot(commands.Bot):
    """Single Discord bot process with Phase 2 economy commands."""

    def __init__(self) -> None:
        intents = discord.Intents.none()
        intents.guilds = True
        super().__init__(command_prefix=commands.when_mentioned, intents=intents)
        self._heartbeat_task: asyncio.Task[None] | None = None

    async def setup_hook(self) -> None:
        await self.load_extension("bot.cogs.economy.commands")
        synced = await self.tree.sync()
        logger.info("Synced %d application commands", len(synced))

    async def on_ready(self) -> None:
        logger.info("Discord bot connected as %s", self.user)
        if self._heartbeat_task is None or self._heartbeat_task.done():
            self._heartbeat_task = asyncio.create_task(self._write_heartbeat())

    async def _write_heartbeat(self) -> None:
        path = settings.bot_heartbeat_path
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        while not self.is_closed():
            with open(path, "w", encoding="utf-8") as heartbeat:
                heartbeat.write(str(time.time()))
            await asyncio.sleep(20)

    async def close(self) -> None:
        if self._heartbeat_task is not None:
            self._heartbeat_task.cancel()
            try:
                await self._heartbeat_task
            except asyncio.CancelledError:
                pass
        try:
            os.remove(settings.bot_heartbeat_path)
        except FileNotFoundError:
            pass
        await super().close()


async def main() -> None:
    if not settings.discord_token:
        raise RuntimeError("DISCORD_TOKEN must be configured before starting the bot.")
    bot = ForgeEconomyBot()
    async with bot:
        await bot.start(settings.discord_token)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Bot shutdown requested.")
