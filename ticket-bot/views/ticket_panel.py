from __future__ import annotations

import discord

from utils.config import BotConfig


class TicketPanel(discord.ui.View):
    def __init__(self, config: BotConfig) -> None:
        super().__init__(timeout=None)
        options = [
            discord.SelectOption(label=category.name, value=category.key, description=category.description[:100])
            for category in config.categories[:25]
        ]
        self.add_item(CategorySelect(options))


class CategorySelect(discord.ui.Select):
    def __init__(self, options: list[discord.SelectOption]) -> None:
        super().__init__(
            placeholder="Select a category to create a ticket",
            min_values=1,
            max_values=1,
            options=options,
            custom_id="ticket:category",
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        cog = interaction.client.get_cog("Tickets")
        category = cog._category(self.values[0])
        if category is None:
            await interaction.response.send_message(
                "That ticket category is no longer available. Please use the current panel.", ephemeral=True
            )
            return
        await interaction.response.send_message(
            f"Create a **{category.name}** ticket?",
            view=CategoryConfirmView(category.key),
            ephemeral=True,
        )


class CategoryConfirmView(discord.ui.View):
    def __init__(self, category_key: str) -> None:
        super().__init__(timeout=120)
        self.category_key = category_key

    @discord.ui.button(label="Create ticket", style=discord.ButtonStyle.primary)
    async def create(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        cog = interaction.client.get_cog("Tickets")
        await cog.create_ticket_interaction(interaction, self.category_key)

    async def on_timeout(self) -> None:
        for child in self.children:
            if isinstance(child, discord.ui.Button):
                child.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass
