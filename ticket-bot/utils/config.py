from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv


@dataclass(frozen=True)
class TicketCategory:
    key: str
    name: str
    description: str
    welcome_message: str
    discord_category_id: int


@dataclass(frozen=True)
class BotConfig:
    guild_id: int
    support_role_ids: tuple[int, ...]
    administrator_role_ids: tuple[int, ...]
    transcript_channel_id: int
    log_channel_id: int
    max_open_tickets_per_user: int
    ticket_name_format: str
    database_path: str
    transcript_directory: str
    colors: dict[str, int]
    panel: dict[str, str]
    categories: tuple[TicketCategory, ...]
    token: str

    @classmethod
    def load(cls, config_path: str | None = None) -> "BotConfig":
        load_dotenv()
        path = Path(config_path or os.getenv("TICKET_CONFIG_PATH", "config.yaml"))
        with path.open(encoding="utf-8") as config_file:
            raw: dict[str, Any] = yaml.safe_load(config_file) or {}

        categories = tuple(
            TicketCategory(
                key=str(item["key"]),
                name=str(item["name"]),
                description=str(item["description"]),
                welcome_message=str(item["welcome_message"]),
                discord_category_id=int(item.get("discord_category_id", 0)),
            )
            for item in raw.get("categories", [])
        )
        if not categories:
            raise ValueError("At least one ticket category must be configured.")
        if len({item.key for item in categories}) != len(categories):
            raise ValueError("Ticket category keys must be unique.")

        def color(value: Any) -> int:
            if isinstance(value, str):
                return int(value.removeprefix("#"), 16)
            return int(value)

        colors = {name: color(value) for name, value in raw.get("colors", {}).items()}
        required_colors = {"primary", "success", "warning", "error"}
        if not required_colors.issubset(colors):
            raise ValueError(f"Configure all embed colors: {', '.join(sorted(required_colors))}.")

        max_open = int(raw.get("max_open_tickets_per_user", 1))
        if max_open < 1:
            raise ValueError("max_open_tickets_per_user must be at least 1.")

        return cls(
            guild_id=int(raw.get("guild_id", 0)),
            support_role_ids=tuple(int(value) for value in raw.get("support_role_ids", [])),
            administrator_role_ids=tuple(int(value) for value in raw.get("administrator_role_ids", [])),
            transcript_channel_id=int(raw.get("transcript_channel_id", 0)),
            log_channel_id=int(raw.get("log_channel_id", 0)),
            max_open_tickets_per_user=max_open,
            ticket_name_format=str(raw.get("ticket_name_format", "ticket-{ticket_id:06d}-{username}")),
            database_path=os.getenv("TICKET_DATABASE_PATH", str(raw.get("database_path", "data/tickets.sqlite3"))),
            transcript_directory=os.getenv(
                "TICKET_TRANSCRIPT_DIR", str(raw.get("transcript_directory", "data/transcripts"))
            ),
            colors=colors,
            panel={str(k): str(v) for k, v in raw.get("panel", {}).items()},
            categories=categories,
            token=os.getenv("DISCORD_TOKEN", ""),
        )
