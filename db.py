import asyncio
import json
import os
import secrets

import asyncpg

pool = None
# Set once init_db has created every table (pool is set before that).
schema_ready = asyncio.Event()


async def init_db():
    global pool
    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        raise RuntimeError("DATABASE_URL is not set. Did you load .env?")
    
    pool = await asyncpg.create_pool(
        dsn=db_url,
        server_settings={"application_name": "parurubot"},
        # asyncpg opens 10 connections by default; each is a Postgres process using RAM on the 1 GB e2-micro
        min_size=1,
        max_size=4,
    )
    async with pool.acquire() as conn:
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS quotes (
                id SERIAL PRIMARY KEY,
                key TEXT UNIQUE NOT NULL,
                value TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT NOW()
            )
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS reminders (
                id SERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL,
                channel_id BIGINT NOT NULL,
                message TEXT NOT NULL,
                remind_at TIMESTAMPTZ NOT NULL,
                created_at TIMESTAMPTZ DEFAULT NOW()
            )
        """)
        await conn.execute("""
            ALTER TABLE reminders
                ADD COLUMN IF NOT EXISTS recur_every TEXT,
                ADD COLUMN IF NOT EXISTS recur_anchor TIMESTAMPTZ,
                ADD COLUMN IF NOT EXISTS code TEXT,
                ADD COLUMN IF NOT EXISTS recur_tz TEXT
        """)
        await conn.execute("""
            UPDATE reminders SET code = substr(md5(random()::text || id::text), 1, 6)
            WHERE code IS NULL
        """)
        await conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS reminders_code_idx ON reminders (code)"
        )
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS tasklists (
                message_id BIGINT PRIMARY KEY,
                channel_id BIGINT NOT NULL,
                author_id BIGINT NOT NULL,
                author_name TEXT NOT NULL,
                tasks JSONB NOT NULL,
                created_at TIMESTAMPTZ DEFAULT NOW()
            )
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS signup_sheets (
                message_id BIGINT PRIMARY KEY,
                channel_id BIGINT NOT NULL,
                creator_id BIGINT NOT NULL,
                creator_name TEXT NOT NULL,
                title TEXT NOT NULL,
                cap INT,
                signups JSONB NOT NULL DEFAULT '{}',
                guest_counts JSONB NOT NULL DEFAULT '{}',
                created_at TIMESTAMPTZ DEFAULT NOW()
            )
        """)
        await conn.execute("""
            ALTER TABLE signup_sheets
                ADD COLUMN IF NOT EXISTS closed BOOLEAN NOT NULL DEFAULT FALSE
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS memories (
                id SERIAL PRIMARY KEY,
                guild_id BIGINT NOT NULL,
                user_id BIGINT,
                name TEXT,
                kind TEXT NOT NULL,
                content TEXT NOT NULL,
                joke BOOLEAN NOT NULL DEFAULT FALSE,
                added_by BIGINT NOT NULL,
                source_message_id BIGINT,
                created_at TIMESTAMPTZ DEFAULT NOW(),
                updated_at TIMESTAMPTZ DEFAULT NOW()
            )
        """)
        await conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS memories_name_idx
                ON memories (guild_id, content) WHERE kind = 'name'
        """)
        await conn.execute(
            "CREATE INDEX IF NOT EXISTS memories_user_idx ON memories (guild_id, user_id)"
        )
        async with conn.transaction():  # atomic so a dashboard write never lands with no trigger
            await conn.execute("""
                CREATE SCHEMA IF NOT EXISTS dashboard;

                CREATE OR REPLACE FUNCTION notify_bot_change() RETURNS trigger AS $$
                DECLARE
                    rec jsonb;
                BEGIN
                    -- the bot's own writes (button clicks, fired reminders) must not echo back to it
                    IF current_setting('application_name', true) = 'parurubot' THEN
                        RETURN NULL;
                    END IF;
                    rec := to_jsonb(CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END);
                    PERFORM pg_notify('bot_changes', json_build_object(
                        'table', TG_TABLE_NAME,
                        'op', TG_OP,
                        'id', (rec ->> TG_ARGV[0])::bigint,
                        'channel_id', (rec ->> 'channel_id')::bigint
                    )::text);
                    RETURN NULL;
                END;
                $$ LANGUAGE plpgsql;
            """)
            for table, key in (
                ("reminders", "id"),
                ("tasklists", "message_id"),
                ("signup_sheets", "message_id"),
            ):
                await conn.execute(f"DROP TRIGGER IF EXISTS bot_change ON {table}")
                await conn.execute(
                    f"CREATE TRIGGER bot_change AFTER INSERT OR UPDATE OR DELETE ON {table} "
                    f"FOR EACH ROW EXECUTE FUNCTION notify_bot_change('{key}')"
                )
    schema_ready.set()


async def add_quote(key, value):
    async with pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO quotes(key, value) VALUES($1, $2) "
            "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value",
            key, value
        )


async def remove_quote(key):
    async with pool.acquire() as conn:
        result = await conn.execute("DELETE FROM quotes WHERE key = $1", key)
        return result == "DELETE 1"


async def get_all_keys():
    async with pool.acquire() as conn:
        rows = await conn.fetch("SELECT key FROM quotes")
        return [row["key"] for row in rows]


async def get_random_quote():
    async with pool.acquire() as conn:
        return await conn.fetchrow(
            "SELECT key, value FROM quotes ORDER BY random() LIMIT 1"
        )


async def get_quote_by_key(key):
    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT value FROM quotes WHERE key = $1", key)
        return row["value"] if row else None


async def add_reminder(
    user_id, channel_id, message, remind_at, recur_every=None, recur_anchor=None,
    recur_tz=None,
):
    """Insert a reminder. Returns (id, code); code is the random public ID shown to users."""
    async with pool.acquire() as conn:
        for _ in range(5):
            code = secrets.token_hex(3)
            try:
                reminder_id = await conn.fetchval(
                    """
                    INSERT INTO reminders (
                        user_id, channel_id, message, remind_at,
                        recur_every, recur_anchor, code, recur_tz
                    )
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                    RETURNING id
                    """,
                    user_id,
                    channel_id,
                    message,
                    remind_at,
                    recur_every,
                    recur_anchor,
                    code,
                    recur_tz,
                )
                return reminder_id, code
            except asyncpg.UniqueViolationError:
                continue
        raise RuntimeError("Could not generate a unique reminder code")


async def update_reminder_time(reminder_id, remind_at):
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE reminders SET remind_at = $2 WHERE id = $1", reminder_id, remind_at
        )


async def get_reminder_by_code(code):
    async with pool.acquire() as conn:
        return await conn.fetchrow("SELECT * FROM reminders WHERE code = $1", code)


async def get_reminder(reminder_id):
    async with pool.acquire() as conn:
        return await conn.fetchrow("SELECT * FROM reminders WHERE id = $1", reminder_id)


async def get_user_reminders(user_id):
    async with pool.acquire() as conn:
        return await conn.fetch(
            "SELECT * FROM reminders WHERE user_id = $1 ORDER BY remind_at", user_id
        )


async def delete_reminder(reminder_id):
    async with pool.acquire() as conn:
        await conn.execute("DELETE FROM reminders WHERE id = $1", reminder_id)


async def get_all_reminders():
    async with pool.acquire() as conn:
        return await conn.fetch("SELECT * FROM reminders ORDER BY remind_at")


async def get_upcoming_reminders(limit=5):
    async with pool.acquire() as conn:
        return await conn.fetch(
            """
            SELECT * FROM reminders
            WHERE remind_at > NOW()
            ORDER BY remind_at
            LIMIT $1
            """,
            limit,
        )


def _parse_tasklist_tasks(raw):
    if isinstance(raw, str):
        return json.loads(raw)
    return list(raw)


async def save_tasklist(message_id, channel_id, author_id, author_name, tasks):
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO tasklists (message_id, channel_id, author_id, author_name, tasks)
            VALUES ($1, $2, $3, $4, $5::jsonb)
            ON CONFLICT (message_id) DO UPDATE SET
                channel_id = EXCLUDED.channel_id,
                author_id = EXCLUDED.author_id,
                author_name = EXCLUDED.author_name,
                tasks = EXCLUDED.tasks
            """,
            message_id,
            channel_id,
            author_id,
            author_name,
            json.dumps(tasks),
        )


async def get_tasklist(message_id):
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT * FROM tasklists WHERE message_id = $1", message_id
        )
        if row is None:
            return None
        return {
            "message_id": row["message_id"],
            "channel_id": row["channel_id"],
            "author_id": row["author_id"],
            "author_name": row["author_name"],
            "tasks": _parse_tasklist_tasks(row["tasks"]),
        }


async def get_all_tasklists():
    async with pool.acquire() as conn:
        rows = await conn.fetch("SELECT * FROM tasklists ORDER BY created_at")
        return [
            {
                "message_id": row["message_id"],
                "channel_id": row["channel_id"],
                "author_id": row["author_id"],
                "author_name": row["author_name"],
                "tasks": _parse_tasklist_tasks(row["tasks"]),
            }
            for row in rows
        ]


async def delete_tasklist(message_id):
    async with pool.acquire() as conn:
        await conn.execute("DELETE FROM tasklists WHERE message_id = $1", message_id)


def _parse_int_keyed_json(raw):
    data = json.loads(raw) if isinstance(raw, str) else dict(raw)
    return {int(key): value for key, value in data.items()}


async def save_signup_sheet(
    message_id,
    channel_id,
    creator_id,
    creator_name,
    title,
    cap,
    signups,
    guest_counts,
    closed=False,
):
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO signup_sheets (
                message_id, channel_id, creator_id, creator_name,
                title, cap, signups, guest_counts, closed
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb, $8::jsonb, $9)
            ON CONFLICT (message_id) DO UPDATE SET
                channel_id = EXCLUDED.channel_id,
                creator_id = EXCLUDED.creator_id,
                creator_name = EXCLUDED.creator_name,
                title = EXCLUDED.title,
                cap = EXCLUDED.cap,
                signups = EXCLUDED.signups,
                guest_counts = EXCLUDED.guest_counts,
                closed = EXCLUDED.closed
            """,
            message_id,
            channel_id,
            creator_id,
            creator_name,
            title,
            cap,
            json.dumps({str(k): v for k, v in signups.items()}),
            json.dumps({str(k): v for k, v in guest_counts.items()}),
            closed,
        )


async def delete_signup_sheet(message_id):
    async with pool.acquire() as conn:
        await conn.execute("DELETE FROM signup_sheets WHERE message_id = $1", message_id)


def _signup_sheet_from_row(row) -> dict:
    return {
        "message_id": row["message_id"],
        "channel_id": row["channel_id"],
        "creator_id": row["creator_id"],
        "creator_name": row["creator_name"],
        "title": row["title"],
        "cap": row["cap"],
        "signups": _parse_int_keyed_json(row["signups"]),
        "guest_counts": _parse_int_keyed_json(row["guest_counts"]),
        "closed": row["closed"],
    }


async def get_signup_sheet(message_id):
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT * FROM signup_sheets WHERE message_id = $1", message_id
        )
        return _signup_sheet_from_row(row) if row else None


async def get_all_signup_sheets():
    async with pool.acquire() as conn:
        rows = await conn.fetch("SELECT * FROM signup_sheets ORDER BY created_at")
        return [_signup_sheet_from_row(row) for row in rows]


_MEMORY_COLUMNS = (
    "id, guild_id, user_id, name, kind, content, joke, added_by, source_message_id"
)


async def add_memory(
    guild_id, user_id, name, kind, content, joke, added_by, source_message_id
):
    async with pool.acquire() as conn:
        return await conn.fetchval(
            """
            INSERT INTO memories (
                guild_id, user_id, name, kind, content, joke, added_by, source_message_id
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
            RETURNING id
            """,
            guild_id,
            user_id,
            name,
            kind,
            content,
            joke,
            added_by,
            source_message_id,
        )


async def update_memory(memory_id, content, joke):
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE memories SET content = $2, joke = $3, updated_at = NOW() WHERE id = $1",
            memory_id,
            content,
            joke,
        )


async def delete_memory(memory_id):
    async with pool.acquire() as conn:
        await conn.execute("DELETE FROM memories WHERE id = $1", memory_id)


async def get_memory(memory_id):
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"SELECT {_MEMORY_COLUMNS} FROM memories WHERE id = $1", memory_id
        )
        return dict(row) if row else None


async def get_user_memories(guild_id, user_id):
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"SELECT {_MEMORY_COLUMNS} FROM memories "
            "WHERE guild_id = $1 AND user_id = $2 ORDER BY created_at, id",
            guild_id,
            user_id,
        )
        return [dict(row) for row in rows]


async def get_name_memories(guild_id, name):
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"SELECT {_MEMORY_COLUMNS} FROM memories "
            "WHERE guild_id = $1 AND name = $2 AND user_id IS NULL "
            "ORDER BY created_at, id",
            guild_id,
            name,
        )
        return [dict(row) for row in rows]


async def get_links(guild_id):
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT content, user_id FROM memories WHERE guild_id = $1 AND kind = 'name'",
            guild_id,
        )
        return {row["content"]: row["user_id"] for row in rows}


async def link_name(guild_id, name, user_id, added_by, source_message_id):
    """Link a name to a user and merge that name's memories into the user."""
    async with pool.acquire() as conn:
        async with conn.transaction():
            memory_id = await conn.fetchval(
                """
                INSERT INTO memories (
                    guild_id, user_id, name, kind, content, added_by, source_message_id
                )
                VALUES ($1, $2, $3, 'name', $3, $4, $5)
                RETURNING id
                """,
                guild_id,
                user_id,
                name,
                added_by,
                source_message_id,
            )
            # same normalization as memory_rules._fact_key
            await conn.execute(
                """
                DELETE FROM memories f USING memories u
                WHERE f.guild_id = $1 AND f.name = $2 AND f.user_id IS NULL AND f.kind = 'fact'
                  AND u.guild_id = $1 AND u.user_id = $3 AND u.kind = 'fact'
                  AND btrim(regexp_replace(rtrim(lower(f.content), '.!? '), '\\s+', ' ', 'g'))
                    = btrim(regexp_replace(rtrim(lower(u.content), '.!? '), '\\s+', ' ', 'g'))
                """,
                guild_id,
                name,
                user_id,
            )
            await conn.execute(
                "UPDATE memories SET user_id = $3 "
                "WHERE guild_id = $1 AND name = $2 AND user_id IS NULL",
                guild_id,
                name,
                user_id,
            )
            return memory_id


async def unlink_name(guild_id, name):
    """Remove a name link; memories said under that name move back to the name."""
    async with pool.acquire() as conn:
        async with conn.transaction():
            user_id = await conn.fetchval(
                "DELETE FROM memories WHERE guild_id = $1 AND kind = 'name' "
                "AND content = $2 RETURNING user_id",
                guild_id,
                name,
            )
            if user_id is None:
                return
            await conn.execute(
                "UPDATE memories SET user_id = NULL WHERE guild_id = $1 AND name = $2 "
                "AND kind = 'fact' AND user_id = $3",
                guild_id,
                name,
                user_id,
            )
