# Ticket Bot

A self-hosted Discord support-ticket bot with persistent SQLite records, private channels, staff claims, close/reopen/delete actions, and HTML transcripts. It is an independent application and does not change the neighboring Forge Economy project.

## Requirements

- Python 3.12+ (or Docker Engine with Docker Compose v2)
- A Discord application and bot token
- Bot permissions: Manage Channels, View Channels, Send Messages, Read Message History, Embed Links, Attach Files, and Use Application Commands
- Enable **Server Members Intent** and **Message Content Intent** in the Discord Developer Portal. Message content intent is used to produce accurate transcripts.

Invite the bot with the `bot` and `applications.commands` scopes. Grant the bot role the permissions above and place it above any roles whose channel permissions it needs to manage.

## Configure

From this directory, copy `.env.example` to `.env` and set `DISCORD_TOKEN`. Keep the token private. Edit `config.yaml`:

- Set `guild_id` to your server ID for instant guild command registration; use `0` for global commands.
- Add support and administrator role IDs.
- Set a valid transcript and log text-channel ID, or `0` to disable either destination.
- Configure Discord category IDs and category welcome messages.
- Adjust panel text, embed colors, per-user ticket limit, and channel naming format. The name format supports `{ticket_id}`, `{username}`, and `{user_id}`.

The configured administrator role IDs or Discord administrators can configure the panel. Server members with Manage Server can also run administrator-only setup/configuration commands. A user with Administrator permissions is always treated as support staff.

## Run locally

```sh
cd ticket-bot
python3.12 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env and config.yaml
python bot.py
```

In Discord, use `/ticket setup` in the channel where the panel should appear. Users select a category from the persistent menu, then confirm with the **Create ticket** button to open a private ticket. Running setup again in the same channel updates the saved panel message.

## Docker Compose

```sh
cp .env.example .env
# Edit .env and config.yaml
docker compose up --build -d
docker compose logs -f ticket-bot
```

SQLite data and generated HTML transcripts are stored in the `ticket_data` named volume at `/app/data`. Back up this volume to preserve records and transcripts. Stop the service with `docker compose down`; this keeps the volume.

## Commands and permissions

`/ticket setup` and `/ticket config` are administrator-only. `/ticket stats` is for support staff. Claim, unclaim, reopen, delete, add/remove, and transcript actions validate permissions in the bot. The ticket creator or support staff may close a ticket; only its assignee or an administrator can unclaim it. Closed channels retain staff visibility, remove the creator's access, and can be reopened by staff.

- `/ticket setup` — post a new ticket panel
- `/ticket close` — request confirmation and close the current ticket
- `/ticket reopen` — restore creator access to a closed ticket
- `/ticket claim` and `/ticket unclaim` — assign or release a staff member
- `/ticket add` and `/ticket remove` — manage additional ticket participants
- `/ticket delete` — request confirmation and delete a closed ticket channel while keeping its record/transcript
- `/ticket transcript` — regenerate and optionally deliver an HTML transcript
- `/ticket stats` — show open/closed/total counts
- `/ticket config` — display non-secret configuration

Persistent panel and ticket-control components survive restarts. Database writes enforce the open-ticket limit and claim exclusivity in SQLite transactions/conditional updates. Transcripts are HTML-escaped, include messages, timestamps, attachments, and rendered embed text, and are stored locally before delivery.

## Tests

```sh
pip install -r requirements.txt
pytest
python -m compileall -q .
```
