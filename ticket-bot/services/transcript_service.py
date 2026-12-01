from __future__ import annotations

import html
from datetime import datetime, timezone
from pathlib import Path

import discord

from utils.config import BotConfig


class TranscriptService:
    def __init__(self, config: BotConfig) -> None:
        self.directory = Path(config.transcript_directory)

    async def generate(self, channel: discord.TextChannel, ticket: dict) -> Path:
        self.directory.mkdir(parents=True, exist_ok=True)
        messages = [message async for message in channel.history(limit=None, oldest_first=True)]
        guild = getattr(channel, "guild", None)
        creator = guild.get_member(ticket["creator_id"]) if guild is not None else None
        assignee = (
            guild.get_member(ticket["claimed_by"])
            if guild is not None and ticket.get("claimed_by")
            else None
        )
        creator_name = (
            f"{creator.display_name} (@{creator.name}, {creator.id})"
            if creator is not None else f"User ID: {ticket['creator_id']}"
        )
        assignee_name = (
            f"{assignee.display_name} (@{assignee.name}, {assignee.id})"
            if assignee is not None
            else (f"User ID: {ticket['claimed_by']}" if ticket.get("claimed_by") else "Unassigned")
        )
        lines: list[str] = []
        for message in messages:
            timestamp = message.created_at.strftime("%Y-%m-%d %H:%M:%S UTC")
            content = html.escape(message.clean_content).replace("\n", "<br>")
            details: list[str] = []
            for embed in message.embeds:
                fields = "".join(
                    f"<li><strong>{html.escape(field.name)}</strong>: {html.escape(field.value)}</li>"
                    for field in embed.fields
                )
                details.append(
                    "<div class='embed'>"
                    f"<strong>{html.escape(embed.title or 'Embed')}</strong>"
                    f"<p>{html.escape(embed.description or '')}</p><ul>{fields}</ul></div>"
                )
            for attachment in message.attachments:
                url = html.escape(attachment.url, quote=True)
                name = html.escape(attachment.filename)
                details.append(f"<p>Attachment: <a href='{url}'>{name}</a></p>")
            lines.append(
                "<article><header>"
                f"<strong>{html.escape(message.author.display_name)}</strong> "
                f"<span>@{html.escape(message.author.name)} · {timestamp}</span>"
                f"</header><div>{content or '<em>(no text content)</em>'}</div>{''.join(details)}</article>"
            )

        closed_at = ticket.get("closed_at") or "Not closed"
        document = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Ticket #{ticket['ticket_id']} transcript</title>
<style>
body{{font:15px/1.5 system-ui,sans-serif;background:#f4f5f7;color:#23272a;margin:0;padding:2rem}}
main{{max-width:900px;margin:auto;background:white;border-radius:10px;padding:2rem}}
h1{{margin-top:0}}.meta{{background:#f4f5f7;padding:1rem;border-radius:8px}}
article{{padding:1rem 0;border-bottom:1px solid #e6e8eb;overflow-wrap:anywhere}}
header span{{color:#6b7280;font-size:.9rem;margin-left:.4rem}}.embed{{border-left:4px solid #5865f2;padding:.4rem 1rem;margin:.5rem 0;background:#f7f7f8}}
</style></head><body><main>
<h1>Ticket #{ticket['ticket_id']} transcript</h1>
<section class="meta"><div><strong>Category:</strong> {html.escape(ticket['category_name'])}</div>
<div><strong>Creator:</strong> {html.escape(creator_name)}</div>
<div><strong>Assigned staff:</strong> {html.escape(assignee_name)}</div>
<div><strong>Created:</strong> {html.escape(ticket['created_at'])}</div>
<div><strong>Closed:</strong> {html.escape(closed_at)}</div>
<div><strong>Generated:</strong> {datetime.now(timezone.utc).isoformat()}</div></section>
{''.join(lines)}
</main></body></html>"""
        output = self.directory / f"ticket-{ticket['ticket_id']:06d}.html"
        output.write_text(document, encoding="utf-8")
        return output
