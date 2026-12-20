"""One-off: delete every memory except the KEEP_LINKS name links, in every guild.

Run on the VM, in this order:
  1. sudo systemctl stop parurubot
  2. pg_dump --table=memories "$DATABASE_URL" > memories-backup-2026-12-20.sql
  3. venv/bin/python scripts/wipe_memories.py            (dry run: prints what would go)
  4. venv/bin/python scripts/wipe_memories.py --confirm  (deletes)
  5. sudo systemctl start parurubot   (startup recreates the locked sengakae/eds links;
     the restart also empties the in-memory learner queue)
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv

load_dotenv()

import db

KEEP_LINKS = ("ben", "sengakae")
DOOMED = "NOT (kind = 'name' AND content = ANY($1::text[]))"


async def main(confirm: bool) -> None:
    await db.init_db()
    async with db.pool.acquire() as conn:
        rows = await conn.fetch(
            f"SELECT guild_id, count(*) AS n FROM memories WHERE {DOOMED} GROUP BY guild_id",
            list(KEEP_LINKS),
        )
        for row in rows:
            print(f"guild {row['guild_id']}: {row['n']} memories to delete")
        if not rows:
            print("nothing to delete")
            return
        if not confirm:
            print("dry run; rerun with --confirm to delete")
            return
        result = await conn.execute(f"DELETE FROM memories WHERE {DOOMED}", list(KEEP_LINKS))
        print(f"deleted: {result}")


if __name__ == "__main__":
    asyncio.run(main("--confirm" in sys.argv[1:]))
