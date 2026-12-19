import asyncio
from datetime import datetime, timedelta, timezone

from cogs import remindme
from cogs.remindme import RemindMeCog


def row(id_, message="hi"):
    return {
        "id": id_, "channel_id": 2, "user_id": 3, "message": message,
        "remind_at": datetime.now(timezone.utc) + timedelta(hours=1),
        "recur_every": None, "recur_anchor": None, "recur_tz": None,
    }


def make_cog():
    cog = RemindMeCog(bot=None)
    scheduled = []
    def record(reminder_id, channel_id, user_id, message, remind_at, *rest):
        scheduled.append(dict(id=reminder_id, message=message, remind_at=remind_at))

    cog._schedule = record
    return cog, scheduled


async def sleeper():
    return asyncio.create_task(asyncio.sleep(3600))


def test_update_cancels_old_timer_and_schedules_new_row(monkeypatch):
    new = row(7, "new text")

    async def get_reminder(rid):
        return new

    monkeypatch.setattr(remindme.db, "get_reminder", get_reminder)

    async def go():
        cog, scheduled = make_cog()
        old = cog._tasks[7] = await sleeper()
        await cog.apply_db_change("UPDATE", {"id": 7})
        await asyncio.sleep(0)
        assert old.cancelled() and 7 not in cog._tasks
        assert scheduled[0]["id"] == 7 and scheduled[0]["message"] == "new text"
        assert scheduled[0]["remind_at"] == new["remind_at"]

    asyncio.run(go())


def test_delete_cancels_timer(monkeypatch):
    async def get_reminder(rid):
        raise AssertionError("not expected")

    monkeypatch.setattr(remindme.db, "get_reminder", get_reminder)

    async def go():
        cog, scheduled = make_cog()
        old = cog._tasks[7] = await sleeper()
        await cog.apply_db_change("DELETE", {"id": 7})
        await asyncio.sleep(0)
        assert 7 not in cog._tasks and old.cancelled() and scheduled == []

    asyncio.run(go())


def test_update_for_missing_row_acts_as_delete(monkeypatch):
    async def get_reminder(rid):
        return None

    monkeypatch.setattr(remindme.db, "get_reminder", get_reminder)

    async def go():
        cog, scheduled = make_cog()
        old = cog._tasks[7] = await sleeper()
        await cog.apply_db_change("UPDATE", {"id": 7})
        await asyncio.sleep(0)
        assert 7 not in cog._tasks and old.cancelled() and scheduled == []

    asyncio.run(go())


def test_resync_reschedules_everything_from_db(monkeypatch):
    rows = [row(1), row(2)]

    async def get_all_reminders():
        return rows

    monkeypatch.setattr(remindme.db, "get_all_reminders", get_all_reminders)

    async def go():
        cog, scheduled = make_cog()
        olds = []
        for i in (8, 9):
            cog._tasks[i] = await sleeper()
            olds.append(cog._tasks[i])
        await cog.resync()
        await asyncio.sleep(0)
        assert all(t.cancelled() for t in olds)
        assert cog._tasks == {}
        assert [s["id"] for s in scheduled] == [1, 2]

    asyncio.run(go())


def test_insert_schedules_new_row(monkeypatch):
    async def get_reminder(rid):
        return row(5)

    monkeypatch.setattr(remindme.db, "get_reminder", get_reminder)

    async def go():
        cog, scheduled = make_cog()
        await cog.apply_db_change("INSERT", {"id": 5})
        assert [s["id"] for s in scheduled] == [5]

    asyncio.run(go())


def fire_with_change(monkeypatch, op, reread):
    """Fire a due one-shot reminder; deliver blocks while `op` arrives. Returns (delivered, reads, cog)."""
    delivered, reads = [], []

    async def get_reminder(rid):
        reads.append(rid)
        return reread

    async def delete_reminder(rid):
        pass

    monkeypatch.setattr(remindme.db, "get_reminder", get_reminder)
    monkeypatch.setattr(remindme.db, "delete_reminder", delete_reminder)

    async def go():
        cog = RemindMeCog(bot=None)
        gate = asyncio.Event()

        async def deliver(channel_id, user_id, message):
            await gate.wait()
            delivered.append(message)

        cog._deliver = deliver
        past = datetime.now(timezone.utc) - timedelta(seconds=1)
        cog._schedule(7, 2, 3, "old", past)
        task = cog._tasks[7]
        await asyncio.sleep(0.01)  # now blocked inside deliver
        assert 7 in cog._firing
        await cog.apply_db_change(op, {"id": 7})
        assert not task.cancelled() and delivered == []
        gate.set()
        await asyncio.sleep(0.05)
        assert delivered == ["old"]
        return cog

    return go, delivered, reads


def test_change_mid_delivery_is_deferred_then_reread(monkeypatch):
    go, delivered, reads = fire_with_change(monkeypatch, "UPDATE", row(7, "edited"))

    async def run():
        cog = await go()
        try:
            assert reads == [7] and cog._tasks[7] is not None
            assert not cog._firing and not cog._dirty
        finally:
            for t in cog._tasks.values():
                t.cancel()

    asyncio.run(run())


def test_delete_mid_delivery_leaves_no_task(monkeypatch):
    go, delivered, reads = fire_with_change(monkeypatch, "DELETE", None)

    async def run():
        cog = await go()
        assert reads == [7] and cog._tasks == {}

    asyncio.run(run())
