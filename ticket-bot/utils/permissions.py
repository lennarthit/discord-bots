from __future__ import annotations

import discord

from utils.config import BotConfig


def is_staff(member: discord.Member, config: BotConfig) -> bool:
    if member.guild_permissions.administrator:
        return True
    role_ids = {role.id for role in member.roles}
    return bool(role_ids.intersection(config.support_role_ids + config.administrator_role_ids))


def is_admin(member: discord.Member, config: BotConfig) -> bool:
    if member.guild_permissions.administrator or member.guild_permissions.manage_guild:
        return True
    return any(role.id in config.administrator_role_ids for role in member.roles)
