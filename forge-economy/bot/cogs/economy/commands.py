import logging
from datetime import datetime, timezone

import discord
from discord import app_commands
from discord.ext import commands
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from database.database import SessionFactory
from database.models import DailyReward
from services.economy_service import (
    AlreadyClaimed,
    CooldownActive,
    DuplicateRequest,
    claim_daily,
    claim_work,
    daily_leaderboard,
    get_balance,
    leaderboard,
    transaction_history,
)


logger = logging.getLogger("forge_economy.commands.economy")


def _account_user(user: discord.User | discord.Member) -> str:
    if user.bot:
        raise ValueError("Bot accounts do not have economy accounts.")
    return str(user.id)


class EconomyCog(commands.Cog):
    """Member-facing economy, profile, reward, and history commands."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="balance", description="Show your Fire Coins balance or another member's.")
    @app_commands.describe(member="Member whose balance to view")
    async def balance(self, interaction: discord.Interaction, member: discord.User | None = None) -> None:
        target = member or interaction.user
        try:
            user_id = _account_user(target)
            async with SessionFactory() as session:
                wallet = await get_balance(session, user_id, target.display_name)
            await interaction.response.send_message(
                f"**{target.display_name}** has **{wallet.balance:,} Fire Coins**.",
                ephemeral=target.id == interaction.user.id,
            )
        except ValueError as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
        except SQLAlchemyError:
            logger.exception("Unable to load balance")
            await interaction.response.send_message("Your balance could not be loaded. Please try again.", ephemeral=True)

    @app_commands.command(name="profile", description="View an economy profile.")
    @app_commands.describe(member="Member whose profile to view")
    async def profile(self, interaction: discord.Interaction, member: discord.User | None = None) -> None:
        target = member or interaction.user
        try:
            user_id = _account_user(target)
            async with SessionFactory() as session:
                wallet = await get_balance(session, user_id, target.display_name)
                daily = await session.scalar(
                    __import__("sqlalchemy").select(DailyReward).where(
                        DailyReward.discord_id == user_id,
                        DailyReward.guild_id == str(interaction.guild_id or "direct-message"),
                    )
                )
            embed = discord.Embed(title=f"{target.display_name}'s Forge Profile", color=discord.Color.orange())
            embed.add_field(name="Balance", value=f"{wallet.balance:,} Fire Coins", inline=False)
            embed.add_field(name="Total earned", value=f"{wallet.total_earned:,} Fire Coins")
            embed.add_field(name="Total spent", value=f"{wallet.total_spent:,} Fire Coins")
            embed.add_field(name="Daily streak", value=f"{daily.streak if daily else 0} days")
            await interaction.response.send_message(embed=embed, ephemeral=target.id == interaction.user.id)
        except ValueError as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
        except SQLAlchemyError:
            logger.exception("Unable to load profile")
            await interaction.response.send_message("Your profile could not be loaded. Please try again.", ephemeral=True)

    @app_commands.command(name="leaderboard", description="Show the members with the most Fire Coins.")
    async def leaderboard_command(self, interaction: discord.Interaction) -> None:
        try:
            async with SessionFactory() as session:
                entries = await leaderboard(session, 10)
            lines = [f"**{rank}.** {discord.utils.escape_markdown(user.username or user.discord_id)} — {wallet.balance:,} Fire Coins"
                     for rank, (user, wallet) in enumerate(entries, start=1)]
            await interaction.response.send_message("\n".join(lines) if lines else "No economy accounts yet.", ephemeral=False)
        except SQLAlchemyError:
            logger.exception("Unable to load leaderboard")
            await interaction.response.send_message("The leaderboard could not be loaded. Please try again.", ephemeral=True)

    @app_commands.command(name="work", description="Work to earn Fire Coins.")
    async def work(self, interaction: discord.Interaction) -> None:
        if interaction.user.bot:
            await interaction.response.send_message("Bot accounts cannot earn Fire Coins.", ephemeral=True)
            return
        try:
            async with SessionFactory() as session:
                reward, available_at = await claim_work(
                    session,
                    discord_id=str(interaction.user.id),
                    username=interaction.user.display_name,
                    guild_id=str(interaction.guild_id) if interaction.guild_id else None,
                    interaction_id=str(interaction.id),
                )
            await interaction.response.send_message(
                f"You earned **{reward:,} Fire Coins**. You can work again <t:{int(available_at.timestamp())}:R>!"
            )
        except CooldownActive as exc:
            await interaction.response.send_message(
                f"You are still on cooldown. Try again <t:{int(exc.retry_at.timestamp())}:R>.", ephemeral=True
            )
        except (DuplicateRequest, ValueError) as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
        except (IntegrityError, SQLAlchemyError):
            logger.exception("Work reward failed")
            await interaction.response.send_message("Your work reward could not be processed. Please try again.", ephemeral=True)

    @app_commands.command(name="work-info", description="View work reward and cooldown settings.")
    async def work_info(self, interaction: discord.Interaction) -> None:
        from config import settings

        await interaction.response.send_message(
            f"Work rewards **{settings.work_min_reward:,}–{settings.work_max_reward:,} Fire Coins**. "
            f"Cooldown: **{settings.work_cooldown_seconds // 60} minutes**.", ephemeral=True
        )

    @app_commands.command(name="daily", description="Claim your daily Fire Coins and streak reward.")
    async def daily(self, interaction: discord.Interaction) -> None:
        if interaction.user.bot:
            await interaction.response.send_message("Bot accounts cannot claim Fire Coins.", ephemeral=True)
            return
        try:
            async with SessionFactory() as session:
                amount, streak, _ = await claim_daily(
                    session,
                    discord_id=str(interaction.user.id),
                    username=interaction.user.display_name,
                    guild_id=str(interaction.guild_id) if interaction.guild_id else None,
                    interaction_id=str(interaction.id),
                )
            await interaction.response.send_message(
                f"You claimed **{amount:,} Fire Coins**! Your daily streak is **{streak} days**."
            )
        except AlreadyClaimed as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
        except (DuplicateRequest, ValueError) as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
        except (IntegrityError, SQLAlchemyError):
            logger.exception("Daily reward failed")
            await interaction.response.send_message("Your daily reward could not be processed. Please try again.", ephemeral=True)

    @app_commands.command(name="daily-leaderboard", description="Show the longest daily reward streaks.")
    async def daily_leaderboard_command(self, interaction: discord.Interaction) -> None:
        try:
            async with SessionFactory() as session:
                entries = await daily_leaderboard(session)
            lines = [f"**{rank}.** <@{user_id}> — **{streak} days**" for rank, (user_id, streak) in enumerate(entries, 1)]
            await interaction.response.send_message("\n".join(lines) if lines else "No daily streaks yet.")
        except SQLAlchemyError:
            logger.exception("Unable to load daily leaderboard")
            await interaction.response.send_message("The daily leaderboard could not be loaded.", ephemeral=True)

    @app_commands.command(name="transactions", description="View your recent Fire Coins transactions.")
    @app_commands.describe(limit="Number of recent transactions to display (1–10)")
    async def transactions(self, interaction: discord.Interaction, limit: app_commands.Range[int, 1, 10] = 5) -> None:
        if interaction.user.bot:
            await interaction.response.send_message("Bot accounts do not have transaction history.", ephemeral=True)
            return
        try:
            async with SessionFactory() as session:
                records = await transaction_history(session, str(interaction.user.id), limit)
            lines = [
                f"{record.created_at:%Y-%m-%d %H:%M} UTC · **+{record.amount:,} Fire Coins** · {record.reason or record.kind}"
                for record in records
            ]
            await interaction.response.send_message("\n".join(lines) if lines else "No transactions recorded yet.", ephemeral=True)
        except SQLAlchemyError:
            logger.exception("Unable to load transaction history")
            await interaction.response.send_message("Transaction history could not be loaded.", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(EconomyCog(bot))
