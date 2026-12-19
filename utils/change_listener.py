"""Routes Postgres NOTIFY 'bot_changes' events (from dashboard edits) to the owning cog."""

import asyncio
import json
import logging

import asyncpg

logger = logging.getLogger(__name__)

HANDLERS: dict[str, str] = {
    "reminders": "RemindMeCog",
    "tasklists": "TaskListCog",
    "signup_sheets": "SignupCog",
}


async def dispatch(bot, payload: str) -> None:
    try:
        data = json.loads(payload)
        cog_name = HANDLERS.get(data["table"])
        if cog_name is None:
            logger.warning("change for unknown table: %s", payload)
            return
        cog = bot.get_cog(cog_name)
        if cog is None:
            logger.warning("no cog %s loaded for change: %s", cog_name, payload)
            return
        await cog.apply_db_change(data["op"], data)
    except Exception:
        logger.exception("failed to apply db change: %s", payload)


async def resync_all(bot) -> None:
    for cog_name in HANDLERS.values():
        cog = bot.get_cog(cog_name)
        if cog is not None:
            try:
                await cog.resync()
            except Exception:
                logger.exception("resync failed for %s", cog_name)


async def run_worker(bot, queue: asyncio.Queue) -> None:
    while True:
        payload = await queue.get()
        try:
            if payload is None:  # resync sentinel, queued so it never races a change
                await resync_all(bot)
            else:
                await dispatch(bot, payload)
        finally:
            queue.task_done()


async def run_change_listener(bot, dsn: str, queue: asyncio.Queue) -> None:
    attempt = 0
    needs_resync = False  # true after any failed or dropped attempt
    while True:
        conn = None
        try:
            conn = await asyncpg.connect(dsn, server_settings={"application_name": "parurubot-listener"})
            dropped = asyncio.Event()
            conn.add_termination_listener(lambda _conn: dropped.set())
            await conn.add_listener("bot_changes", lambda _c, _pid, _ch, payload: queue.put_nowait(payload))
            attempt = 0
            if needs_resync:
                # notifications sent while disconnected are lost, so rebuild from the DB
                queue.put_nowait(None)
            logger.info("change listener connected")
            await dropped.wait()
            logger.warning("change listener connection dropped")
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("change listener error")
        finally:
            if conn is not None and not conn.is_closed():
                try:
                    await conn.close()
                except Exception:
                    logger.exception("closing change listener connection failed")
        needs_resync = True
        await asyncio.sleep(min(60, 2**attempt))
        attempt += 1


async def partial_message(bot, channel_id: int, message_id: int):
    channel = bot.get_channel(channel_id) or await bot.fetch_channel(channel_id)
    return channel.get_partial_message(message_id)
