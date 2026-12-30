import asyncio
from types import SimpleNamespace as NS

import pytest

import cogs.signup as signup
import utils.tools as tools

MILO = NS(id=1, display_name="milo")


def channel(posted):
    async def send(embed):
        async def edit(embed, view):
            posted.append((embed, view))

        return NS(id=77, edit=edit)

    return NS(id=42, send=send)


def run_tool(monkeypatch, **args):
    posted, published = [], []

    async def publish(bot, view):
        published.append(view)

    monkeypatch.setattr(signup, "_publish_signup", publish)
    cog = signup.SignupCog(bot=NS())
    ctx = tools.ToolContext(bot=NS(get_cog=lambda name: cog if name == "SignupCog" else None),
                            message=NS(channel=channel(posted), author=MILO))
    result = asyncio.run(tools.create_signup_sheet(ctx, **args))
    return result, posted, published, ctx.actions


def test_tool_posts_a_working_sheet(monkeypatch):
    result, posted, published, actions = run_tool(monkeypatch, title=" Game night ", cap=20)
    [view] = published
    assert (view.title, view.cap, view.creator_id, view.channel_id, view.message_id) == (
        "Game night", 20, 1, 42, 77)
    assert posted[0][1] is view
    assert result == {"result": "posted", "title": "Game night", "cap": 20}
    assert actions == ["posted signup sheet: Game night"]


def test_cap_is_optional(monkeypatch):
    result, _, published, _ = run_tool(monkeypatch, title="Potluck")
    assert result["cap"] is None and published[0].cap is None


@pytest.mark.parametrize("args, error", [
    ({"title": "  "}, "A title is required."),
    ({"title": "x" * 257}, "Title must be 256 characters or fewer."),
    ({"title": "Trip", "cap": 0}, "Cap must be at least 1."),
    ({"title": "Trip", "cap": 501}, "Cap must be 500 or fewer."),
])
def test_same_limits_as_the_command(monkeypatch, args, error):
    result, posted, _, actions = run_tool(monkeypatch, **args)
    assert result == {"error": error} and posted == [] and actions == []


def test_tool_is_declared():
    names = {d["name"] for d in tools.TOOL_DECLARATIONS}
    assert "create_signup_sheet" in names and "create_signup_sheet" in tools.HANDLERS
