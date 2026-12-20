import asyncio
import logging
import os
import sys
from pathlib import Path

import discord
from discord.ext import commands, tasks
from dotenv import load_dotenv

from db import get_quote_by_key, init_db
from history import add_message_to_history, get_channel_history
from utils.ai import chat_with_ai, convert_pil_to_part
from utils.change_listener import run_change_listener, run_worker
from utils.identity import replies_to, speaker_label, user_turn
from utils.links import download_images, extract_youtube_urls, image_urls
from utils.messages import split_message
from utils.notes import load_personal_notes, search_personal_notes, sync_all_sheets
from utils.tools import ToolContext

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("parurubot")

load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")

listener_started = False
_background_tasks: set = set()

MAX_IMAGES = 10
MAX_VIDEOS = 1
AI_TIMEOUT = 300

intents = discord.Intents.default()
intents.message_content = True
# Member names let the memory learner tell server members from outsiders.
intents.members = True

bot = commands.Bot(
    command_prefix="!",
    intents=intents,
    # bot text comes from users and Gemini; never let it ping @everyone or a role
    allowed_mentions=discord.AllowedMentions(everyone=False, roles=False),
)


@tasks.loop(hours=24)
async def sheet_sync():
    await asyncio.get_running_loop().run_in_executor(None, sync_all_sheets)


@bot.event
async def on_ready():
    """Called when the bot is ready and connected"""
    logger.info(f"Logged in as {bot.user}")

    try:
        await init_db()
        logger.info("DB connected successfully and pool initialized")
    except Exception as e:
        logger.exception(f"Failed to connect to DB: {e}")
        import sys

        sys.exit(1)

    global listener_started
    if not listener_started:  # on_ready fires again on gateway reconnect
        listener_started = True
        queue = asyncio.Queue()
        for coro in (run_worker(bot, queue), run_change_listener(bot, os.getenv("DATABASE_URL"), queue)):
            task = asyncio.create_task(coro)
            _background_tasks.add(task)  # strong ref so the task is not garbage-collected
            task.add_done_callback(_background_tasks.discard)

    loop = asyncio.get_running_loop()
    await loop.run_in_executor(None, load_personal_notes)
    # after load_personal_notes so its cleanup pass runs first; on_ready fires again on reconnect
    if not sheet_sync.is_running():
        sheet_sync.start()

    server_count = len(bot.guilds)
    for server in bot.guilds:
        logger.info(f"- {server.id} (name: {server.name})")

    logger.info(f"ParuruBot is in {server_count} server(s).")


@bot.event
async def on_message(message):
    """Handle incoming messages"""
    if message.author == bot.user:
        return

    content = message.content.split()
    if not content and not message.attachments:
        return

    if content:
        if content[0].startswith("!"):
            keyword = content[0][1:]

            if bot.get_command(keyword):
                bot.dispatch("paruru_called", message)
                await bot.process_commands(message)
                return

            quote = await get_quote_by_key(keyword)
            if quote:
                bot.dispatch("paruru_called", message)
                await message.channel.send(quote)
                return

            return

        if content[0].lower() == ("paruru,"):
            bot.dispatch("paruru_called", message)
            await handle_ai_chat(message)
            return

    if replies_to(message, bot.user):
        bot.dispatch("paruru_called", message)
        await handle_ai_chat(message)
        return

    message_content = message.content

    youtube_urls, stripped_text = extract_youtube_urls(message_content)
    # only the URLs: images are downloaded when someone asks paruru, not for every message
    message_images = image_urls(stripped_text, message.attachments)
    attached = len(image_urls("", message.attachments))

    if attached:
        message_content += f" [sent {attached} image(s)]"
    if youtube_urls:
        message_content += f" [shared {len(youtube_urls)} YouTube video(s)]"

    if not message.content.startswith("!"):
        add_message_to_history(
            message.channel.id,
            speaker_label(message.author),
            message_content,
            is_bot=False,
            images=message_images,
            videos=youtube_urls,
        )


HISTORY_IMAGE_TRIES = 3


async def latest_history_images(history_messages):
    """Download the images of the newest history message that has any.

    History keeps image URLs only. A message whose links turn out not to be images
    (an article, an expired Discord attachment) is skipped, up to HISTORY_IMAGE_TRIES.
    Returns (index of that message, images), or (None, []).
    """
    tries = HISTORY_IMAGE_TRIES
    for i in range(len(history_messages) - 1, -1, -1):
        if not history_messages[i]["images"]:
            continue
        images = await download_images(history_messages[i]["images"][:MAX_IMAGES])
        if images:
            return i, images
        tries -= 1
        if not tries:
            break
    return None, []


def build_history_context(history_messages, image_index=None, images=()):
    """Build the history turn sent to the AI.

    Only one message, the newest with images, has them attached (`image_index`).
    YouTube videos are referenced by the URL in the message text only: re-sending them
    made every query slow, and one unavailable video broke every query until !clear.
    """
    if not history_messages:
        return ""

    conversation_parts = [{"text": "Here's the recent conversation context:"}]
    for i, msg in enumerate(history_messages):
        conversation_parts.append({"text": f"{msg['author']}: {msg['content']}"})
        if i == image_index:
            for img in images:
                conversation_parts.append(convert_pil_to_part(img))

    return {"role": "user", "parts": conversation_parts}


async def handle_ai_chat(message):
    """Handle AI chat: messages starting with 'paruru,' or replying to paruru"""
    cleaned_content = message.content.strip()
    if cleaned_content[:7].lower() == "paruru,":
        cleaned_content = cleaned_content[7:].strip()

    try:
        channel_id = message.channel.id

        current_image_urls = []
        current_videos = []

        """Check current message"""
        urls, stripped_text = extract_youtube_urls(cleaned_content)
        current_videos.extend(urls)
        current_image_urls.extend(image_urls(stripped_text, message.attachments))

        """Check replied message"""
        replied_msg = None
        if message.reference:
            try:
                replied_msg = message.reference.resolved
                if replied_msg is None:
                    replied_msg = await message.channel.fetch_message(
                        message.reference.message_id
                    )
                urls, stripped_text = extract_youtube_urls(replied_msg.content)
                current_videos.extend(urls)
                current_image_urls.extend(image_urls(stripped_text, replied_msg.attachments))
            except discord.NotFound:
                logger.warning("Replied message not found, skipping reply context")
            except discord.HTTPException as e:
                logger.warning(f"Could not fetch replied message: {e}")

        current_images = await download_images(current_image_urls)
        if current_images:
            logger.info(f"Found {len(current_images)} images")

        if current_videos:
            logger.info(f"Found {len(current_videos)} YouTube URLs: {current_videos}")

        if not cleaned_content and not current_images and not current_videos:
            await message.channel.send("you gotta say something tho")
            return

        if len(current_images) > MAX_IMAGES:
            logger.info(f"Limiting images from {len(current_images)} to {MAX_IMAGES}")
            current_images = current_images[:MAX_IMAGES]

        if len(current_videos) > MAX_VIDEOS:
            logger.info(
                f"Limiting YouTube URLs from {len(current_videos)} to {MAX_VIDEOS}"
            )
            current_videos = current_videos[:MAX_VIDEOS]

        history_messages = get_channel_history(channel_id, include_media=True)
        image_index, history_images = (None, [])
        if not (current_images or current_videos):
            image_index, history_images = await latest_history_images(history_messages)
        history_has_images = bool(history_images)
        # Recorded after reading history: this message is the prompt, not its own context.
        # Without it, a follow-up only sees paruru's last answer, not the question.
        add_message_to_history(channel_id, speaker_label(message.author), message.content)

        relevant_notes = await asyncio.to_thread(
            search_personal_notes, cleaned_content, n_results=2
        )
        notes_context = ""
        if relevant_notes:
            notes_context = (
                f"\n\nRelevant information from your personal notes:\n{relevant_notes}"
            )
            logger.info("Found relevant notes for this query")

        tool_ctx = ToolContext(bot=bot, message=message)

        async def ask(include_images):
            history_context = build_history_context(
                history_messages, image_index if include_images else None, history_images
            )
            return await asyncio.wait_for(
                chat_with_ai(
                    user_turn(message.author, cleaned_content, replied_msg),
                    tool_ctx,
                    history_context,
                    notes_context,
                    current_images,
                    current_videos,
                ),
                timeout=AI_TIMEOUT,
            )

        async with message.channel.typing():
            try:
                try:
                    response_text = await ask(include_images=True)
                except asyncio.TimeoutError:
                    raise
                except Exception as e:
                    # A bad image in history would otherwise break every query until !clear.
                    # Don't retry once a tool has changed something, or it would run twice.
                    if not history_has_images or tool_ctx.actions:
                        raise
                    logger.warning(
                        f"AI request with history images failed ({e}); "
                        "retrying with text-only history"
                    )
                    response_text = await ask(include_images=False)
            except asyncio.TimeoutError:
                logger.warning("AI response timed out")
                reply = "that took too much thinking, gonna take a nap..."
                if tool_ctx.actions:
                    reply += "\nbut i did get this done: " + "; ".join(tool_ctx.actions)
                await message.channel.send(reply)
                return

        logger.info(f"Response: {response_text}")
        add_message_to_history(
            message.channel.id,
            "Bot",
            response_text,
            is_bot=True,
            images=current_image_urls,
            videos=current_videos,
        )

        for chunk in split_message(response_text):
            await message.channel.send(chunk)

    except Exception as e:
        logger.exception(f"Error generating response: {e}")
        await message.channel.send("oops, something broke, gimme a sec...")


async def load_cogs():
    cog_dir = Path("cogs")
    loaded_cogs = 0
    failed_cogs = 0

    for cog_file in cog_dir.glob("*.py"):
        if cog_file.name == "__init__.py":
            continue

        extension_name = f"cogs.{cog_file.stem}"
        try:
            await bot.load_extension(extension_name)
            logger.info(f"Loaded {extension_name}")
            loaded_cogs += 1
        except Exception as e:
            logger.exception(f"Failed to load {extension_name}: {e}")
            failed_cogs += 1

    logger.info(f"\nCog loading complete: {loaded_cogs} loaded, {failed_cogs} failed")
    if loaded_cogs > 0:
        logger.info(f"Active cogs: {', '.join(bot.cogs.keys())}")


async def main():
    async with bot:
        await load_cogs()
        await bot.start(DISCORD_TOKEN)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("ParuruBot killed by user.")
