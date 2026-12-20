import asyncio
from types import SimpleNamespace as NS

import pytest

import main
from cogs.memories import MemoriesCog
from tests.fake_store import FakeStore

BOT = NS(id=999, bot=True)
MILO = NS(id=1, display_name="milo", bot=False)


def reply(content, to):
    return NS(content=content, attachments=[], author=MILO, channel=NS(id=42),
              reference=NS(resolved=NS(author=to, content="earlier")))


@pytest.fixture
def routed(monkeypatch):
    calls = []

    async def fake_chat(message):
        calls.append(message.content)

    monkeypatch.setattr(main, "handle_ai_chat", fake_chat)
    monkeypatch.setattr(main.bot._connection, "user", BOT)
    monkeypatch.setattr(main.bot, "dispatch", lambda *a: None)
    monkeypatch.setattr(main, "add_message_to_history", lambda *a, **k: None)
    return calls


def test_reply_to_paruru_gets_an_answer(routed):
    asyncio.run(main.on_message(reply("what about tomorrow", BOT)))
    assert routed == ["what about tomorrow"]


def test_reply_to_someone_else_is_ignored(routed):
    asyncio.run(main.on_message(reply("what about tomorrow", MILO)))
    assert routed == []


def test_command_sent_as_a_reply_stays_a_command(routed, monkeypatch):
    async def no_quote(_key):
        return None

    monkeypatch.setattr(main, "get_quote_by_key", no_quote)
    asyncio.run(main.on_message(reply("!nosuchcommand", BOT)))
    assert routed == []


@pytest.mark.parametrize("content, prompt", [
    ("paruru, hi", "hi"),
    ("Paruru,hi", "hi"),
    ("what about tomorrow", "what about tomorrow"),
])
def test_prompt_strips_only_the_paruru_prefix(monkeypatch, content, prompt):
    seen = []

    async def fake_chat(turn, *rest):
        seen.append(turn.split("\n", 1)[1])
        return "ok"

    async def no_images(*_a):
        return []

    async def send(_text):
        pass

    class Typing:
        async def __aenter__(self):
            pass

        async def __aexit__(self, *a):
            pass

    monkeypatch.setattr(main, "chat_with_ai", fake_chat)
    monkeypatch.setattr(main, "search_personal_notes", lambda *a, **k: None)
    monkeypatch.setattr(main, "download_images", no_images)
    message = NS(content=content, attachments=[], reference=None, author=MILO,
                 channel=NS(id=7, send=send, typing=Typing))
    asyncio.run(main.handle_ai_chat(message))
    assert seen == [prompt]


def test_reply_to_paruru_counts_as_said_to_paruru():
    cog = MemoriesCog(bot=NS(user=BOT), store=FakeStore())
    message = NS(id=5, content="i moved to atlantis", clean_content="i moved to atlantis",
                 author=MILO, channel=NS(id=42), guild=NS(id=1), mentions=[],
                 created_at=None, reference=NS(resolved=NS(author=BOT)))
    asyncio.run(cog.on_message(message))
    [queued] = cog.queue._channels[42].messages
    assert queued.direct is True
