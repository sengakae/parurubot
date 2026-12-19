"""Manual check that non-bot writes fire bot_changes notifications (use a non-production DB).

Run db.init_db() first (start the bot once), then:
    venv/Scripts/python.exe scripts/check_change_notify.py
"""

import asyncio
import json
import os
import secrets
import sys

import asyncpg
from dotenv import load_dotenv

load_dotenv()

INSERT = (
    "INSERT INTO reminders (user_id, channel_id, message, remind_at, code) "
    "VALUES (0, 0, 'notify check', now() + interval '1 day', $1) RETURNING id"
)


async def main():
    dsn = os.environ["DATABASE_URL"]
    queue = asyncio.Queue()
    listener = await asyncpg.connect(dsn)
    await listener.add_listener("bot_changes", lambda c, pid, ch, p: queue.put_nowait(json.loads(p)))
    code = "zz" + secrets.token_hex(2)
    try:
        conn = await asyncpg.connect(dsn, server_settings={"application_name": "check-script"})
        rid = await conn.fetchval(INSERT, code)
        await conn.execute("UPDATE reminders SET message = 'changed' WHERE id = $1", rid)
        await conn.execute("DELETE FROM reminders WHERE id = $1", rid)
        await conn.close()
        got = [await asyncio.wait_for(queue.get(), 2) for _ in range(3)]
        want = [("INSERT", rid), ("UPDATE", rid), ("DELETE", rid)]
        assert [(g["op"], g["id"]) for g in got] == want, f"expected {want}, got {got}"
        assert all(g["table"] == "reminders" for g in got), got

        bot = await asyncpg.connect(dsn, server_settings={"application_name": "parurubot"})
        rid = await bot.fetchval(INSERT, code)
        await bot.execute("DELETE FROM reminders WHERE id = $1", rid)
        await bot.close()
        await asyncio.sleep(1)
        assert queue.empty(), f"bot's own writes notified: {queue.get_nowait()}"
        print("OK")
    except Exception as e:
        print(f"FAIL: {e!r}")
        sys.exit(1)
    finally:
        await listener.execute("DELETE FROM reminders WHERE code = $1", code)
        await listener.close()


asyncio.run(main())
