import asyncio
import json
from types import SimpleNamespace as NS

from utils import change_listener as cl


class FakeCog:
    def __init__(self, calls):
        self.calls = calls

    async def apply_db_change(self, op, data):
        self.calls.append((op, data))


class RaisingCog:
    async def apply_db_change(self, op, data):
        raise RuntimeError("boom")


class SlowCog:
    def __init__(self, calls):
        self.calls = calls

    async def apply_db_change(self, op, data):
        self.calls.append(("start", op))
        await asyncio.sleep(0)
        self.calls.append(("end", op))


def test_dispatch_routes_by_table():
    calls = []
    cog = FakeCog(calls)
    bot = NS(get_cog=lambda name: cog if name == "TaskListCog" else None)
    asyncio.run(cl.dispatch(bot, json.dumps({"table": "tasklists", "op": "UPDATE", "id": 5, "channel_id": 9})))
    assert calls == [("UPDATE", {"table": "tasklists", "op": "UPDATE", "id": 5, "channel_id": 9})]


def test_dispatch_swallows_unknown_table_missing_cog_and_handler_errors(caplog):
    calls = []
    bot = NS(get_cog=lambda name: FakeCog(calls))
    caplog.clear()
    asyncio.run(cl.dispatch(bot, json.dumps({"table": "quotes", "op": "UPDATE", "id": 1, "channel_id": 1})))
    assert calls == []
    assert any(r.levelname in ("WARNING", "ERROR") for r in caplog.records)

    bot = NS(get_cog=lambda name: None)
    caplog.clear()
    asyncio.run(cl.dispatch(bot, json.dumps({"table": "reminders", "op": "UPDATE", "id": 1, "channel_id": 1})))
    assert any(r.levelname in ("WARNING", "ERROR") for r in caplog.records)

    bot = NS(get_cog=lambda name: RaisingCog())
    caplog.clear()
    asyncio.run(cl.dispatch(bot, json.dumps({"table": "reminders", "op": "UPDATE", "id": 1, "channel_id": 1})))
    assert any(r.levelname == "ERROR" for r in caplog.records)


def test_worker_handles_payloads_in_order_one_at_a_time():
    calls = []
    bot = NS(get_cog=lambda name: SlowCog(calls))

    async def run():
        queue = asyncio.Queue()
        for op in ("UPDATE", "DELETE"):
            queue.put_nowait(json.dumps({"table": "reminders", "op": op, "id": 1, "channel_id": 1}))
        task = asyncio.create_task(cl.run_worker(bot, queue))
        await queue.join()
        task.cancel()

    asyncio.run(run())
    assert calls == [("start", "UPDATE"), ("end", "UPDATE"), ("start", "DELETE"), ("end", "DELETE")]


def test_worker_none_sentinel_resyncs_each_cog_in_order_with_payloads():
    calls = []

    class Cog:
        def __init__(self, name, fail=False):
            self.name, self.fail = name, fail

        async def apply_db_change(self, op, data):
            calls.append(("change", op))

        async def resync(self):
            calls.append(("resync", self.name))
            if self.fail:
                raise RuntimeError("boom")

    cogs = {"RemindMeCog": Cog("r", fail=True), "TaskListCog": Cog("t"), "SignupCog": Cog("s")}
    bot = NS(get_cog=lambda name: cogs.get(name))

    async def run():
        queue = asyncio.Queue()
        queue.put_nowait(json.dumps({"table": "reminders", "op": "DELETE", "id": 1, "channel_id": 1}))
        queue.put_nowait(None)
        queue.put_nowait(json.dumps({"table": "reminders", "op": "UPDATE", "id": 1, "channel_id": 1}))
        task = asyncio.create_task(cl.run_worker(bot, queue))
        await queue.join()
        task.cancel()

    asyncio.run(run())
    assert calls == [("change", "DELETE"), ("resync", "r"), ("resync", "t"), ("resync", "s"), ("change", "UPDATE")]
