import asyncio
from types import SimpleNamespace as NS

import discord
import pytest

import cogs.signup as su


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


def stored_row(title="Game night", closed=False, message_id=5):
    return {
        "message_id": message_id,
        "channel_id": 9,
        "creator_id": 1,
        "creator_name": "Ann",
        "title": title,
        "cap": None,
        "signups": {},
        "guest_counts": {},
        "closed": closed,
    }


@pytest.fixture
def env(monkeypatch):
    su._live_views.clear()
    msg = FakeMessage()
    rows = {}

    async def partial(bot, channel_id, message_id):
        return msg

    async def get_signup_sheet(message_id):
        return rows.get(message_id)

    async def get_all_signup_sheets():
        return list(rows.values())

    monkeypatch.setattr(su, "partial_message", partial)
    monkeypatch.setattr(su.db, "get_signup_sheet", get_signup_sheet)
    monkeypatch.setattr(su.db, "get_all_signup_sheets", get_all_signup_sheets)
    yield NS(msg=msg, rows=rows, cog=su.SignupCog(FakeBot()))
    su._live_views.clear()


DATA = {"table": "signup_sheets", "op": "UPDATE", "id": 5, "channel_id": 9}


def old_view():
    return su.SignupView("Old", 1, "Ann", 9, 5)


def test_update_rebuilds_view_redraws_message_and_stops_old_view(env):
    async def run():
        old = old_view()
        su._live_views[5] = old
        env.rows[5] = stored_row(title="New")
        await env.cog.apply_db_change("UPDATE", DATA)
        new = su._live_views[5]
        assert old.is_finished()
        assert new is not old and new.title == "New"
        assert env.msg.edits[0]["view"] is new
        assert env.cog.bot.added == [new]

    asyncio.run(run())


def test_update_keeps_closed_sheet_closed(env):
    async def run():
        su._live_views[5] = old_view()
        env.rows[5] = stored_row(closed=True)
        await env.cog.apply_db_change("UPDATE", DATA)
        new = su._live_views[5]
        assert new.closed
        sign = next(i for i in new.children if isinstance(i, su.SignUpButton))
        assert sign.disabled

    asyncio.run(run())


def test_delete_removes_message_and_view(env):
    async def run():
        old = old_view()
        su._live_views[5] = old
        await env.cog.apply_db_change("DELETE", {**DATA, "op": "DELETE"})
        assert old.is_finished()
        assert 5 not in su._live_views
        assert env.msg.deleted == 1

    asyncio.run(run())


def test_missing_row_acts_as_delete(env):
    async def run():
        su._live_views[5] = old_view()
        await env.cog.apply_db_change("UPDATE", DATA)
        assert 5 not in su._live_views
        assert env.msg.deleted == 1
        assert env.msg.edits == []

    asyncio.run(run())


def test_message_already_gone_is_not_an_error(env):
    async def run():
        env.msg.fail = not_found()
        su._live_views[5] = old_view()
        env.rows[5] = stored_row()
        await env.cog.apply_db_change("UPDATE", DATA)  # edit raises NotFound
        del env.rows[5]
        await env.cog.apply_db_change("DELETE", DATA)  # delete raises NotFound
        assert 5 not in su._live_views

    asyncio.run(run())


def test_resync_deletes_views_whose_rows_are_gone(env):
    async def run():
        su._live_views[5] = old_view()
        env.rows[6] = stored_row(title="Z", message_id=6)
        await env.cog.resync()
        assert env.msg.deleted == 1
        assert 5 not in su._live_views
        assert su._live_views[6].title == "Z"

    asyncio.run(run())


def test_delete_button_pops_live_view(env, monkeypatch):
    async def fake_delete(message_id):
        pass

    monkeypatch.setattr(su.db, "delete_signup_sheet", fake_delete)

    async def run():
        view = old_view()
        su._live_views[5] = view
        button = next(i for i in view.children if isinstance(i, su.DeleteSignupButton))
        sent = []

        async def edit_message(**kwargs):
            sent.append(kwargs)

        interaction = NS(
            user=NS(id=1), response=NS(edit_message=edit_message)
        )
        await button.callback(interaction)
        assert 5 not in su._live_views

    asyncio.run(run())
