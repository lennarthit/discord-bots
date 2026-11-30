import os
import sys
import time


heartbeat_path = os.environ.get("BOT_HEARTBEAT_PATH", "/app/data/bot-heartbeat")
try:
    with open(heartbeat_path, encoding="utf-8") as heartbeat:
        timestamp = float(heartbeat.read().strip())
except (OSError, ValueError):
    print("Bot heartbeat is missing or invalid.", file=sys.stderr)
    raise SystemExit(1)

if time.time() - timestamp > 90:
    print("Bot heartbeat is stale.", file=sys.stderr)
    raise SystemExit(1)
