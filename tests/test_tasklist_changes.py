import asyncio
from types import SimpleNamespace as NS

import discord
import pytest

import cogs.tasklist as tl


def not_found():
    return discord.NotFound(NS(status=404, reason="Not Found"), "Unknown Message")


class FakeMessage:
    def __init__(self, fail=None):
        self.edits = []
        self.deleted = 0
        self.fail = fail

    async def edit(self, **kwargs):
        if self.fail:
            raise self.fail
        self.edits.append(kwargs)

    async def delete(self):
        if self.fail:
            raise self.fail
        self.deleted += 1


class FakeBot:
    def __init__(self):
        self.added = []

    def add_view(self, view):
        self.added.append(view)


def stored_row(tasks):
    return {
        "message_id": 5,
        "channel_id": 9,
        "author_id": 1,
        "author_name": "Ann",
        "tasks": tasks,
    }


@pytest.fixture
def env(monkeypatch):
    tl._live_views.clear()
    tl._open_editors.clear()
    msg = FakeMessage()
    rows = {}

    async def partial(bot, channel_id, message_id):
        return msg

    async def get_tasklist(message_id):
        return rows.get(message_id)

    async def get_all_tasklists():
        return list(rows.values())

    monkeypatch.setattr(tl, "partial_message", partial)
    monkeypatch.setattr(tl.db, "get_tasklist", get_tasklist)
    monkeypatch.setattr(tl.db, "get_all_tasklists", get_all_tasklists)
    yield NS(msg=msg, rows=rows, bot=FakeBot(), cog=tl.TaskListCog(FakeBot()))
    tl._live_views.clear()
    tl._open_editors.clear()


DATA = {"table": "tasklists", "op": "UPDATE", "id": 5, "channel_id": 9}


def test_update_rebuilds_view_redraws_message_and_stops_old_view(env):
    async def run():
        old = tl.TaskListView("Ann", 1, 9, 5, task_texts=["a"])
        tl._live_views[5] = old
        env.rows[5] = stored_row([{"text": "b", "done": True}])
        await env.cog.apply_db_change("UPDATE", DATA)
        new = tl._live_views[5]
        assert old.is_finished()
        assert new is not old and new.tasks == [{"text": "b", "done": True}]
        assert env.msg.edits[0]["view"] is new
        assert env.cog.bot.added == [new]

    asyncio.run(run())


def test_update_closes_open_editor(env):
    async def run():
        editor = tl.TaskListPublishedEditView(
            tasks=[{"text": "a", "done": False}],
            author_id=1,
            author_name="Ann",
            channel_id=9,
            message_id=5,
            bot=env.bot,
        )
        tl._open_editors[5] = editor
        env.rows[5] = stored_row([{"text": "b", "done": False}])
        await env.cog.apply_db_change("UPDATE", DATA)
        assert editor.is_finished()
        assert 5 not in tl._open_editors

    asyncio.run(run())


def test_delete_removes_message_and_view(env):
    async def run():
        old = tl.TaskListView("Ann", 1, 9, 5, task_texts=["a"])
        tl._live_views[5] = old
        await env.cog.apply_db_change("DELETE", {**DATA, "op": "DELETE"})
        assert old.is_finished()
        assert 5 not in tl._live_views
        assert env.msg.deleted == 1

    asyncio.run(run())


def test_missing_row_acts_as_delete(env):
    async def run():
        tl._live_views[5] = tl.TaskListView("Ann", 1, 9, 5, task_texts=["a"])
        await env.cog.apply_db_change("UPDATE", DATA)
        assert 5 not in tl._live_views
        assert env.msg.deleted == 1
        assert env.msg.edits == []

    asyncio.run(run())


def test_message_already_gone_is_not_an_error(env):
    async def run():
        env.msg.fail = not_found()
        tl._live_views[5] = tl.TaskListView("Ann", 1, 9, 5, task_texts=["a"])
        env.rows[5] = stored_row([{"text": "b", "done": False}])
        await env.cog.apply_db_change("UPDATE", DATA)  # edit raises NotFound
        del env.rows[5]
        await env.cog.apply_db_change("DELETE", DATA)  # delete raises NotFound
        assert 5 not in tl._live_views

    asyncio.run(run())


def test_resync_deletes_views_whose_rows_are_gone(env):
    async def run():
        tl._live_views[5] = tl.TaskListView("Ann", 1, 9, 5, task_texts=["a"])
        env.rows[6] = {**stored_row([{"text": "z", "done": False}]), "message_id": 6}
        await env.cog.resync()
        assert env.msg.deleted == 1
        assert 5 not in tl._live_views
        assert tl._live_views[6].tasks == [{"text": "z", "done": False}]

    asyncio.run(run())


def test_completed_list_is_not_deleted_by_resync(env, monkeypatch):
    async def run():
        deleted = []

        async def delete_tasklist(message_id):
            deleted.append(message_id)

        async def edit_message(**kwargs):
            pass

        monkeypatch.setattr(tl.db, "delete_tasklist", delete_tasklist)
        view = tl.TaskListView("Ann", 1, 9, 5, task_texts=["a"])
        tl._live_views[5] = view
        interaction = NS(response=NS(edit_message=edit_message))
        await view.children[0].callback(interaction)
        assert deleted == [5]
        await env.cog.resync()
        assert env.msg.deleted == 0

    asyncio.run(run())
