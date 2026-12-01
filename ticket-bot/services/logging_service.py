from __future__ import annotations

import logging

import discord

from utils.config import BotConfig

logger = logging.getLogger(__name__)


class TicketLogger:
    def __init__(self, bot: discord.Client, config: BotConfig) -> None:
        self.bot = bot
        self.config = config

    async def log(self, guild: discord.Guild, title: str, description: str, color: int) -> None:
        if not self.config.log_channel_id:
            return
        channel = guild.get_channel(self.config.log_channel_id)
        if not isinstance(channel, discord.TextChannel):
            logger.warning("Configured ticket log channel %s is unavailable", self.config.log_channel_id)
            return
        embed = discord.Embed(title=title, description=description, color=color, timestamp=discord.utils.utcnow())
        try:
            await channel.send(embed=embed)
        except discord.HTTPException:
            logger.exception("Could not send ticket log to channel %s", channel.id)
