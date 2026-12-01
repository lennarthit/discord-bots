from __future__ import annotations

import logging
import re
from datetime import timezone
from pathlib import Path

import aiosqlite
import discord
from discord import app_commands
from discord.ext import commands

from database.database import TicketDatabase
from services.logging_service import TicketLogger
from services.transcript_service import TranscriptService
from utils.config import BotConfig, TicketCategory
from utils.permissions import is_admin, is_staff
from views.ticket_controls import ConfirmAction, TicketControls
from views.ticket_panel import TicketPanel

logger = logging.getLogger(__name__)


class Tickets(commands.Cog):
    ticket = app_commands.Group(name="ticket", description="Manage support tickets")

    def __init__(
        self,
        bot: commands.Bot,
        config: BotConfig,
        database: TicketDatabase,
        transcripts: TranscriptService,
    ) -> None:
        self.bot = bot
        self.config = config
        self.database = database
        self.transcripts = transcripts
        self.ticket_logger = TicketLogger(bot, config)

    @commands.Cog.listener()
    async def on_app_command_error(
        self, interaction: discord.Interaction, error: app_commands.AppCommandError
    ) -> None:
        logger.error(
            "Unhandled application command error",
            exc_info=(type(error), error, error.__traceback__),
        )
        message = "Something went wrong while processing that command. Please try again later."
        try:
            if interaction.response.is_done():
                await interaction.followup.send(message, ephemeral=True)
            else:
                await interaction.response.send_message(message, ephemeral=True)
        except discord.HTTPException:
            logger.exception("Could not send application command error response")

    async def cog_check(self, ctx: commands.Context) -> bool:
        return True

    def _category(self, key: str) -> TicketCategory | None:
        return next((category for category in self.config.categories if category.key == key), None)

    def _in_configured_guild(self, guild: discord.Guild) -> bool:
        return not self.config.guild_id or guild.id == self.config.guild_id

    async def _reply(self, interaction: discord.Interaction, message: str, *, ephemeral: bool = True) -> None:
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=ephemeral)
        else:
            await interaction.response.send_message(message, ephemeral=ephemeral)

    async def create_ticket_interaction(self, interaction: discord.Interaction, category_key: str) -> None:
        guild = interaction.guild
        user = interaction.user
        category = self._category(category_key)
        if guild is None or not isinstance(user, discord.Member):
            await self._reply(interaction, "Tickets can only be opened in a server.")
            return
        if not self._in_configured_guild(guild):
            await self._reply(interaction, "Ticket creation is not enabled in this server.")
            return
        if category is None:
            await self._reply(interaction, "That ticket category is no longer available. Please use the current panel.")
            return
        await interaction.response.defer(ephemeral=True, thinking=True)

        overwrites: dict[discord.abc.Snowflake, discord.PermissionOverwrite] = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
        }
        bot_member = guild.me
        if bot_member is not None:
            overwrites[bot_member] = discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True, manage_channels=True
            )
        for role_id in self.config.support_role_ids + self.config.administrator_role_ids:
            role = guild.get_role(role_id)
            if role is not None:
                overwrites[role] = discord.PermissionOverwrite(
                    view_channel=True, send_messages=True, read_message_history=True
                )

        parent = guild.get_channel(category.discord_category_id) if category.discord_category_id else None
        if parent is not None and not isinstance(parent, discord.CategoryChannel):
            logger.warning("Configured category channel %s is not a category", category.discord_category_id)
            parent = None
        elif category.discord_category_id and parent is None:
            logger.warning("Configured category channel %s is unavailable", category.discord_category_id)

        channel: discord.TextChannel | None = None

        async def rollback_channel(reason: str) -> None:
            if channel is None:
                return
            try:
                await self.database.delete_unstarted_ticket(channel.id)
            except aiosqlite.Error:
                logger.exception("Could not roll back failed ticket record for channel %s", channel.id)
            try:
                await channel.delete(reason=reason)
            except discord.HTTPException:
                logger.exception("Could not clean up failed ticket channel %s", channel.id)

        try:
            channel = await guild.create_text_channel(
                name=f"ticket-opening-{user.name}"[:100],
                category=parent,
                overwrites=overwrites,
                topic=f"Support ticket for {user} | Category: {category.name}",
                reason=f"Ticket opened by {user}",
            )
            ticket_id = await self.database.create_ticket(
                guild_id=guild.id,
                channel_id=channel.id,
                creator_id=user.id,
                category_key=category.key,
                category_name=category.name,
                created_at=discord.utils.utcnow().astimezone(timezone.utc).isoformat(),
                max_open=self.config.max_open_tickets_per_user,
            )
            safe_username = re.sub(r"[^a-z0-9-]", "-", user.name.lower()).strip("-") or "user"
            channel_name = self.config.ticket_name_format.format(
                ticket_id=ticket_id, username=safe_username, user_id=user.id
            )[:100]
            await channel.edit(name=channel_name)
            embed = discord.Embed(
                title=category.name,
                description=category.welcome_message,
                color=self.config.colors["primary"],
                timestamp=discord.utils.utcnow(),
            )
            embed.add_field(name="Ticket", value=f"#{ticket_id}", inline=True)
            embed.add_field(name="Opened by", value=user.mention, inline=True)
            embed.add_field(name="Status", value="Open", inline=True)
            await channel.send(content=user.mention, embed=embed, view=TicketControls())
            await self.ticket_logger.log(
                guild, "Ticket created", f"Ticket **#{ticket_id}** opened by {user.mention} ({category.name}).",
                self.config.colors["success"],
            )
        except ValueError as error:
            if channel is not None:
                await rollback_channel("Ticket setup failed")
            if str(error) == "open_ticket_limit":
                await interaction.followup.send(
                    f"You already have the maximum number of open tickets ({self.config.max_open_tickets_per_user}).",
                    ephemeral=True,
                )
                return
            raise
        except aiosqlite.Error:
            logger.exception("Database error while opening ticket for user %s", user.id)
            await rollback_channel("Ticket storage failed")
            await interaction.followup.send(
                "The ticket could not be created because the ticket database is unavailable. Please try again later.",
                ephemeral=True,
            )
        except discord.HTTPException:
            logger.exception("Discord API error while opening ticket for user %s", user.id)
            await rollback_channel("Ticket setup failed")
            await interaction.followup.send(
                "The ticket could not be created because Discord returned an error. Please try again later.",
                ephemeral=True,
            )
            return
        await interaction.followup.send(f"Your ticket is ready: {channel.mention}", ephemeral=True)

    async def _ticket_context(
        self, interaction: discord.Interaction
    ) -> tuple[discord.Guild, discord.TextChannel, dict] | None:
        if not isinstance(interaction.guild, discord.Guild) or not isinstance(interaction.channel, discord.TextChannel):
            await self._reply(interaction, "This action is only available in a ticket channel.")
            return None
        ticket = await self.database.get_ticket(interaction.channel.id)
        if ticket is None:
            await self._reply(interaction, "This channel is not a registered ticket.")
            return None
        if ticket["guild_id"] != interaction.guild.id:
            await self._reply(interaction, "This ticket belongs to another server.")
            return None
        return interaction.guild, interaction.channel, ticket

    async def claim_interaction(self, interaction: discord.Interaction) -> None:
        if not isinstance(interaction.user, discord.Member) or not is_staff(interaction.user, self.config):
            await self._reply(interaction, "Only support staff can claim tickets.")
            return
        context = await self._ticket_context(interaction)
        if context is None:
            return
        guild, channel, ticket = context
        if ticket["status"] != "open":
            await self._reply(interaction, "This ticket is closed.")
            return
        if not await self.database.claim(channel.id, interaction.user.id):
            current = await self.database.get_ticket(channel.id)
            message = (
                f"This ticket is already claimed by <@{current['claimed_by']}>."
                if current and current["claimed_by"]
                else "This ticket can no longer be claimed."
            )
            await self._reply(interaction, message)
            return
        await self._reply(interaction, f"You claimed ticket **#{ticket['ticket_id']}**.")
        await channel.send(f"Ticket claimed by {interaction.user.mention}.")
        await self.ticket_logger.log(
            guild, "Ticket claimed",
            f"Ticket **#{ticket['ticket_id']}** claimed by {interaction.user.mention}.",
            self.config.colors["primary"],
        )

    async def confirm_close(self, interaction: discord.Interaction) -> None:
        context = await self._ticket_context(interaction)
        if context is None:
            return
        guild, channel, ticket = context
        if not isinstance(interaction.user, discord.Member):
            await self._reply(interaction, "This action is unavailable.")
            return
        if interaction.user.id != ticket["creator_id"] and not is_staff(interaction.user, self.config):
            await self._reply(interaction, "Only the ticket creator or support staff can close this ticket.")
            return
        if ticket["status"] != "open":
            await self._reply(interaction, "This ticket is already closed.")
            return

        async def close_callback(confirm_interaction: discord.Interaction) -> None:
            await confirm_interaction.response.defer(ephemeral=True, thinking=True)
            await self._close_ticket(confirm_interaction, guild, channel, ticket)

        view = ConfirmAction(interaction.user.id, close_callback)
        await interaction.response.send_message(
            f"Close ticket **#{ticket['ticket_id']}**? A transcript will be saved.", view=view, ephemeral=True
        )

    async def _close_ticket(
        self,
        interaction: discord.Interaction,
        guild: discord.Guild,
        channel: discord.TextChannel,
        ticket: dict,
    ) -> None:
        creator = guild.get_member(ticket["creator_id"]) or discord.Object(id=ticket["creator_id"])
        closed_at = discord.utils.utcnow().astimezone(timezone.utc).isoformat()
        ticket_for_transcript = dict(ticket, closed_at=closed_at)
        try:
            path = await self.transcripts.generate(channel, ticket_for_transcript)
            await channel.set_permissions(creator, view_channel=False, send_messages=False, reason="Ticket closed")
            changed = await self.database.close_ticket(channel.id, closed_at, str(path))
            if not changed:
                await channel.set_permissions(
                    creator, view_channel=True, send_messages=True, read_message_history=True,
                    reason="Ticket close did not complete",
                )
                await interaction.followup.send("This ticket is no longer open.", ephemeral=True)
                return
        except (discord.HTTPException, OSError, aiosqlite.Error):
            logger.exception("Could not close ticket %s", ticket["ticket_id"])
            try:
                await channel.set_permissions(
                    creator, view_channel=True, send_messages=True, read_message_history=True,
                    reason="Ticket close did not complete",
                )
            except discord.HTTPException:
                logger.exception("Could not restore creator access to ticket %s", ticket["ticket_id"])
            await interaction.followup.send(
                "The ticket could not be closed. Check the bot's channel permissions and transcript storage.",
                ephemeral=True,
            )
            return
        await interaction.followup.send(
            f"Ticket **#{ticket['ticket_id']}** closed. Transcript saved to `{path.name}`.", ephemeral=True
        )
        await self.ticket_logger.log(
            guild, "Ticket closed", f"Ticket **#{ticket['ticket_id']}** closed by {interaction.user.mention}.",
            self.config.colors["warning"],
        )

    async def _staff_ticket(self, interaction: discord.Interaction):
        context = await self._ticket_context(interaction)
        if context is None:
            return None
        if not isinstance(interaction.user, discord.Member) or not is_staff(interaction.user, self.config):
            await self._reply(interaction, "Only support staff can manage tickets.")
            return None
        return context

    @ticket.command(name="setup", description="Create or update the ticket panel in this channel")
    async def setup_panel(self, interaction: discord.Interaction) -> None:
        if not isinstance(interaction.guild, discord.Guild) or not isinstance(interaction.user, discord.Member):
            await self._reply(interaction, "Use this command in a server.")
            return
        if not is_admin(interaction.user, self.config):
            await self._reply(interaction, "You need server management permissions to configure the ticket panel.")
            return
        if not self._in_configured_guild(interaction.guild):
            await self._reply(interaction, "Ticket configuration is not enabled in this server.")
            return
        if not isinstance(interaction.channel, discord.TextChannel):
            await self._reply(interaction, "Choose a standard text channel for the ticket panel.")
            return
        embed = discord.Embed(
            title=self.config.panel.get("title", "Contact Support"),
            description=self.config.panel.get("description", "Choose a category to create a ticket."),
            color=self.config.colors["primary"],
        )
        footer = self.config.panel.get("footer", "")
        if footer:
            embed.set_footer(text=footer)
        existing = await self.database.get_panel(interaction.guild.id)
        message = None
        if existing:
            old_channel = self.bot.get_channel(existing[0])
            if old_channel is None:
                try:
                    old_channel = await self.bot.fetch_channel(existing[0])
                except discord.NotFound:
                    old_channel = None
                except discord.HTTPException:
                    logger.exception("Could not access saved ticket panel channel %s", existing[0])
                    await self._reply(interaction, "Could not access the current panel. Check bot permissions there.")
                    return
            if isinstance(old_channel, discord.TextChannel):
                try:
                    old_message = await old_channel.fetch_message(existing[1])
                    if old_channel.id == interaction.channel.id:
                        await old_message.edit(embed=embed, view=TicketPanel(self.config))
                        message = old_message
                    else:
                        await old_message.delete(reason="Ticket panel moved")
                except discord.NotFound:
                    pass
                except discord.HTTPException:
                    logger.exception("Could not update or move the saved ticket panel")
                    await self._reply(interaction, "Could not update the existing panel. Check bot permissions there.")
                    return
        try:
            if message is None:
                message = await interaction.channel.send(embed=embed, view=TicketPanel(self.config))
                await self.database.save_panel(interaction.guild.id, interaction.channel.id, message.id)
        except discord.HTTPException:
            logger.exception("Could not send ticket panel")
            await self._reply(interaction, "Could not create the panel. Check the bot's channel permissions.")
            return
        await self._reply(interaction, f"Ticket panel created: [open panel]({message.jump_url}).")

    @ticket.command(name="close", description="Close the current ticket")
    async def close_command(self, interaction: discord.Interaction) -> None:
        await self.confirm_close(interaction)

    @ticket.command(name="claim", description="Claim the current ticket")
    async def claim_command(self, interaction: discord.Interaction) -> None:
        await self.claim_interaction(interaction)

    @ticket.command(name="unclaim", description="Unclaim the current ticket")
    async def unclaim_command(self, interaction: discord.Interaction) -> None:
        context = await self._staff_ticket(interaction)
        if context is None:
            return
        guild, channel, ticket = context
        if ticket["status"] != "open":
            await self._reply(interaction, "This ticket is closed.")
            return
        if not await self.database.unclaim(
            channel.id, interaction.user.id, admin=is_admin(interaction.user, self.config)
        ):
            await self._reply(interaction, "Only the assigned staff member or an administrator can unclaim this ticket.")
            return
        await self._reply(interaction, f"Ticket **#{ticket['ticket_id']}** is unclaimed.")
        await channel.send(f"Ticket unclaimed by {interaction.user.mention}.")
        await self.ticket_logger.log(
            guild, "Ticket unclaimed", f"Ticket **#{ticket['ticket_id']}** unclaimed by {interaction.user.mention}.",
            self.config.colors["primary"],
        )

    @ticket.command(name="reopen", description="Reopen a closed ticket")
    async def reopen_command(self, interaction: discord.Interaction) -> None:
        context = await self._staff_ticket(interaction)
        if context is None:
            return
        guild, channel, ticket = context
        if ticket["status"] != "closed":
            await self._reply(interaction, "This ticket is already open.")
            return
        creator = guild.get_member(ticket["creator_id"]) or discord.Object(id=ticket["creator_id"])
        try:
            await channel.set_permissions(
                creator, view_channel=True, send_messages=True, read_message_history=True, reason="Ticket reopened"
            )
            changed = await self.database.reopen_ticket(channel.id)
            if not changed:
                await channel.set_permissions(creator, view_channel=False, send_messages=False)
                await self._reply(interaction, "This ticket could not be reopened because its status changed.")
                return
        except (discord.HTTPException, aiosqlite.Error):
            logger.exception("Could not reopen ticket %s", ticket["ticket_id"])
            try:
                await channel.set_permissions(creator, view_channel=False, send_messages=False)
            except discord.HTTPException:
                logger.exception("Could not restore closed permissions for ticket %s", ticket["ticket_id"])
            await self._reply(interaction, "Could not restore the ticket creator's channel permissions.")
            return
        await self._reply(interaction, f"Ticket **#{ticket['ticket_id']}** reopened.")
        await channel.send(f"Ticket reopened by {interaction.user.mention}.")
        await self.ticket_logger.log(
            guild, "Ticket reopened", f"Ticket **#{ticket['ticket_id']}** reopened by {interaction.user.mention}.",
            self.config.colors["success"],
        )

    @ticket.command(name="add", description="Give a member access to this ticket")
    @app_commands.describe(member="Member to add to this ticket")
    async def add_member(self, interaction: discord.Interaction, member: discord.Member) -> None:
        context = await self._staff_ticket(interaction)
        if context is None:
            return
        guild, channel, ticket = context
        if ticket["status"] != "open":
            await self._reply(interaction, "Reopen the ticket before adding members.")
            return
        try:
            await channel.set_permissions(
                member, view_channel=True, send_messages=True, read_message_history=True, reason="Added to ticket"
            )
        except discord.HTTPException:
            logger.exception("Could not add member %s to ticket %s", member.id, ticket["ticket_id"])
            await self._reply(interaction, "Could not update this member's ticket permissions.")
            return
        await self._reply(interaction, f"{member.mention} was added to ticket **#{ticket['ticket_id']}**.")
        await self.ticket_logger.log(
            guild, "Member added to ticket",
            f"{member.mention} added to ticket **#{ticket['ticket_id']}** by {interaction.user.mention}.",
            self.config.colors["primary"],
        )

    @ticket.command(name="remove", description="Remove a member's access to this ticket")
    @app_commands.describe(member="Member to remove from this ticket")
    async def remove_member(self, interaction: discord.Interaction, member: discord.Member) -> None:
        context = await self._staff_ticket(interaction)
        if context is None:
            return
        guild, channel, ticket = context
        if member.id == ticket["creator_id"]:
            await self._reply(interaction, "The ticket creator cannot be removed. Close the ticket instead.")
            return
        try:
            await channel.set_permissions(member, overwrite=None, reason="Removed from ticket")
        except discord.HTTPException:
            logger.exception("Could not remove member %s from ticket %s", member.id, ticket["ticket_id"])
            await self._reply(interaction, "Could not update this member's ticket permissions.")
            return
        await self._reply(interaction, f"{member.mention} was removed from ticket **#{ticket['ticket_id']}**.")
        await self.ticket_logger.log(
            guild, "Member removed from ticket",
            f"{member.mention} removed from ticket **#{ticket['ticket_id']}** by {interaction.user.mention}.",
            self.config.colors["warning"],
        )

    @ticket.command(name="delete", description="Delete this ticket channel")
    async def delete_command(self, interaction: discord.Interaction) -> None:
        context = await self._staff_ticket(interaction)
        if context is None:
            return
        guild, channel, ticket = context
        if ticket["status"] != "closed":
            await self._reply(interaction, "Close the ticket before deleting it.")
            return

        async def delete_callback(confirm_interaction: discord.Interaction) -> None:
            await confirm_interaction.response.defer(ephemeral=True, thinking=True)
            try:
                path = Path(ticket["transcript_path"]) if ticket.get("transcript_path") else None
                if path is None or not path.exists():
                    path = await self.transcripts.generate(channel, ticket)
                    await self.database.save_transcript(channel.id, str(path))
                await channel.delete(reason=f"Ticket #{ticket['ticket_id']} deleted by {confirm_interaction.user}")
            except (discord.HTTPException, OSError, aiosqlite.Error):
                logger.exception("Could not delete ticket %s", ticket["ticket_id"])
                await confirm_interaction.followup.send(
                    "Could not delete this ticket. Its record and transcript have been preserved.", ephemeral=True
                )
                return
            await confirm_interaction.followup.send(
                f"Ticket **#{ticket['ticket_id']}** deleted. Transcript retained as `{path.name}`.", ephemeral=True
            )
            await self.ticket_logger.log(
                guild, "Ticket deleted",
                f"Ticket **#{ticket['ticket_id']}** deleted by {confirm_interaction.user.mention}.",
                self.config.colors["error"],
            )

        await interaction.response.send_message(
            f"Delete the channel for ticket **#{ticket['ticket_id']}**? The database record and transcript will be kept.",
            view=ConfirmAction(interaction.user.id, delete_callback),
            ephemeral=True,
        )

    @ticket.command(name="transcript", description="Generate and deliver the current ticket transcript")
    async def transcript_command(self, interaction: discord.Interaction) -> None:
        context = await self._ticket_context(interaction)
        if context is None:
            return
        guild, channel, ticket = context
        if not isinstance(interaction.user, discord.Member):
            await self._reply(interaction, "This action is unavailable.")
            return
        if interaction.user.id != ticket["creator_id"] and not is_staff(interaction.user, self.config):
            await self._reply(interaction, "Only the ticket creator or support staff can generate a transcript.")
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            path = await self.transcripts.generate(channel, ticket)
            await self.database.save_transcript(channel.id, str(path))
            if self.config.transcript_channel_id:
                target = guild.get_channel(self.config.transcript_channel_id)
                if isinstance(target, discord.TextChannel):
                    await target.send(
                        content=f"Transcript for ticket **#{ticket['ticket_id']}**",
                        file=discord.File(path),
                    )
                else:
                    logger.warning("Configured transcript channel %s is unavailable", self.config.transcript_channel_id)
            await interaction.followup.send(
                f"Transcript generated for ticket **#{ticket['ticket_id']}**.", ephemeral=True
            )
        except (discord.HTTPException, OSError, aiosqlite.Error):
            logger.exception("Could not generate/deliver transcript for ticket %s", ticket["ticket_id"])
            await interaction.followup.send("Could not generate or deliver the transcript.", ephemeral=True)

    @ticket.command(name="stats", description="Show ticket statistics for this server")
    async def stats_command(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None:
            await self._reply(interaction, "Use this command in a server.")
            return
        if not isinstance(interaction.user, discord.Member) or not is_staff(interaction.user, self.config):
            await self._reply(interaction, "Only support staff can view ticket statistics.")
            return
        stats = await self.database.statistics(interaction.guild.id)
        embed = discord.Embed(title="Ticket statistics", color=self.config.colors["primary"])
        embed.add_field(name="Total", value=str(stats["total"]))
        embed.add_field(name="Open", value=str(stats["open"]))
        embed.add_field(name="Closed", value=str(stats["closed"]))
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @ticket.command(name="config", description="Display non-sensitive ticket configuration")
    async def config_command(self, interaction: discord.Interaction) -> None:
        if not isinstance(interaction.user, discord.Member) or not is_admin(interaction.user, self.config):
            await self._reply(interaction, "Only administrators can view ticket configuration.")
            return
        embed = discord.Embed(title="Ticket configuration", color=self.config.colors["primary"])
        embed.add_field(name="Maximum open tickets per user", value=str(self.config.max_open_tickets_per_user))
        embed.add_field(name="Support roles", value=", ".join(map(str, self.config.support_role_ids)) or "None")
        embed.add_field(
            name="Administrator roles", value=", ".join(map(str, self.config.administrator_role_ids)) or "None"
        )
        embed.add_field(name="Categories", value=", ".join(item.name for item in self.config.categories))
        embed.add_field(
            name="Transcript channel",
            value=str(self.config.transcript_channel_id) if self.config.transcript_channel_id else "Not configured",
        )
        embed.add_field(name="Log channel", value=str(self.config.log_channel_id) if self.config.log_channel_id else "Not configured")
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    config: BotConfig = bot.config
    database: TicketDatabase = bot.database
    await bot.add_cog(Tickets(bot, config, database, TranscriptService(config)))
