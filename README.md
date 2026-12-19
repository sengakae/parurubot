# Parurubot

A feature-rich Discord bot built with Python and Discord.py, featuring AI-powered chat, personal notes management, and utility commands.

## Features

### AI-Powered Chat
- **Natural Conversations**: Chat naturally with "paruru, " followed by your message
- **Context Awareness**: Remembers the last 100 messages in each channel (including its own replies and messages addressed to it) for contextual responses; kept in memory, so it resets on restart or `!clear`
- **Personal Notes Integration**: Searches through your personal notes to provide relevant information
- **Tool Use**: Decides on her own when to search the web, read a link, search notes, check the weather, set/list/cancel reminders, or recap the channel
- **Image Analysis**: Attach images to your messages for AI-powered analysis and description
- **YouTube Integration**: Share YouTube videos for AI discussion and analysis
- **Link Reading**: Ask about a link ("paruru, what is this article about? <url>") and she opens the page and answers from what it actually says; if the page can't be opened (paywall, login, blocked sites like x.com), she falls back to Discord's link preview and says that's all she saw; with no preview either, she says she couldn't open it instead of guessing

### Personal Notes Management
- **Vector Database**: Automatically loads and indexes `.txt`, `.csv`, and `.json` files from the `notes/` folder
- **Semantic Search**: Finds relevant information from your notes using AI-powered search
- **Multiple Formats**: Supports text, CSV, and JSON files with automatic chunking and indexing
- **Google Sheets**: Each template in `templates/` points at a shared Google Sheet; sheets are synced into the vector database on startup and daily

### Utility Commands
- **Quote Management**: Save, retrieve, and manage quotes with keywords
- **Weather Information**: Get current weather data for any city
- **Gear Score Calculator**: Calculate Epic Seven gear scores with various stat types
- **Channel Management**: Purge messages and view conversation history
- **AI Summaries**: Generate intelligent summaries of channel conversations
- **Interactive Checklists**: Build a to-do list with checkboxes and numbered toggle buttons; lists stay interactive after a bot restart
- **Signup Sheets**: Create event signup lists with optional caps and +1 guests; sheets stay interactive after a bot restart
- **Reminders**: Schedule channel reminders with countdowns or datetimes with timezone abbreviations
- **Remote Deployment**: Pull the latest code from git and restart the bot service directly from Discord (owner-only)

## Quick Start

### Prerequisites
- Python 3.10+
- PostgreSQL database
- Discord Bot Token
- Google Gemini API Key
- OpenWeatherMap API Key

### Installation

1. **Clone the repository**

2. **Set up virtual environment**
   ```bash
   python -m venv venv
   # On Windows
   venv\Scripts\activate
   # On macOS/Linux
   source venv/bin/activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Environment Configuration**
   Create a `.env` file in the root directory:
   ```env
   DISCORD_TOKEN=your_discord_bot_token
   DATABASE_URL=postgresql://user:password@localhost:5432/discord_bot
   WEATHER_TOKEN=your_openweathermap_api_key
   GEMINI_API_KEY=your_gemini_api_key
   OWNER_ID=your_discord_user_id
   REPO_PATH=/absolute/path/to/parurubot
   DJANGO_SECRET_KEY=random_secret_for_the_admin_dashboard
   ```

5. **Database Setup**
   - Ensure PostgreSQL is running and `DATABASE_URL` is set in `.env`
   - On first run the bot creates tables for quotes, reminders, task lists, signup sheets and memories, plus the `dashboard` schema and the triggers that tell the bot about dashboard edits

6. **Run the bot**
   ```bash
   python main.py
   ```

## Project Structure

```
discord-bot/
├── cogs/                   # Bot command modules
│   ├── general.py         # General commands (purge, history, summary)
│   ├── weather.py         # Weather information commands
│   ├── gs.py             # Gear score calculator
│   ├── quotes.py         # Quote management commands
│   ├── tasklist.py       # Interactive checklist (persistent)
│   ├── signup.py         # Signup sheets (persistent)
│   ├── remindme.py       # Scheduled reminders (persistent)
│   ├── memories.py       # Memory learning and !aboutme
│   └── update.py         # Owner-only git pull + service restart
├── dashboard/              # Django admin dashboard (own venv and requirements)
├── deploy/                 # systemd unit for the dashboard
├── utils/                  # Utility modules
│   ├── ai.py             # AI chat and summarization
│   ├── tools.py          # Tools the AI chat can call
│   ├── notes.py          # Personal notes and Google Sheet sync
│   ├── memory_*.py       # Memory queue, learner prompt, and rules
│   ├── reminders.py      # Reminder time parsing
│   └── chroma_client.py  # Vector database client
├── templates/              # Google Sheet templates (synced daily)
├── scripts/                # Maintenance scripts
├── tests/                  # pytest suite
├── notes/                  # Personal notes folder (auto-indexed)
├── chroma_db/             # Vector database storage
├── main.py                # Main bot entry point
├── config.py              # Configuration and system prompts
├── db.py                  # Database operations
├── history.py             # Message history management
└── requirements.txt       # Python dependencies
```

## Commands

### AI Chat
- **`paruru, [message]`** - Chat with the AI bot

### Quote Management
- **`!add [keyword] [quote]`** - Save a quote with a keyword
- **`!rm [keyword]`** - Remove a quote by keyword
- **`!showquotes`** - List all quote keywords
- **`!rquote`** - Display a random saved quote
- **`!quote [keyword]`** - Display a specific quote by keyword
- **`![keyword]`** - Shortcut to display a specific quote by keyword

### Utility Commands
- **`!purge [number]`** - Delete the last N messages (max 100) [Requires admin permissions]
- **`!weather [city]`** - Get weather information for a city
- **`!gs [stats]`** - Calculate Epic Seven gear score
  - **Percentage stats** (atk%, def%, hp%, eff, er): bare number, e.g. `8`
  - **Critical stats**: `[num]cc`, `[num]cd`
  - **Speed**: `[num]s`
  - **Flat stats**: `[num]atk`, `[num]def`, `[num]hp`
  - Example: `!gs 8 6 4cc 16cd 4s 30atk`

### History & Analysis
- **`!summary [number|duration]`** - Generate AI summary of last N messages or messages from last X hours/days (e.g., `!summary 50`, `!summary 2h`, `!summary 1d`)
- **`!clear`** - Clear stored AI history for the current channel

### Language Learning Quiz
- **`!v [level] [category]`** - Generate a language quiz question
  - **Levels**: N1-N5 (JLPT), TOPIK1-6, HSK1-9
  - **Categories**: vocab, grammar, reading

### Interactive Checklist
- **`!tasklist`** - Open an interactive checklist builder, then publish a shared to-do list
  - **Add task** - Opens a modal to add one task at a time (up to 25 tasks)
  - **Edit a task** - Dropdown to pick a task and edit it before publishing
  - **Finish** - Publishes the checklist with numbered buttons to mark tasks complete
  - **Cancel** - Aborts without creating the list
  - Only the user who ran the command can use the builder controls
  - Published lists are saved to the database and keep working after the bot restarts
  - The creator gets an ephemeral **Edit list** panel to change tasks on a published list

### Signup Sheets
- **`!signup [cap] [title]`** - Create a signup sheet for an event or activity
  - Optional **cap** limits total headcount (signups + guests), e.g. `!signup 20 Game night`
  - **Guests (+1s)** - Dropdown to select 0–9 additional guests before signing up
  - **Sign up** - Adds your display name to the list (updates your +1 count if you sign up again)
  - **Leave** - Removes yourself from the list
  - **End signup** - Closes the sheet (only the creator who ran `!signup`): the list stays visible but signing up, leaving, and changing guests are disabled
  - **Delete sheet** - Removes the signup sheet (only the creator who ran `!signup`)
  - Sheets are saved to the database and keep working after the bot restarts

### Memories
- Paruru learns facts and running jokes about people in the server from normal conversation, not only from `paruru,` chats
  - Messages wait in memory and are only read when the bot is next called (`paruru,`, a `!` command, or a quote); every channel in that server is processed then, minus the newest 3 messages, which wait for the next call so replies and reactions are visible. Things said straight to paruru (`paruru, ...`) are learned right away
  - Messages deleted before they are read are never saved; edits are read in their latest form
  - Daily game score posts (messages with 3 or more square emoji like 🟩🟨⬛) are ignored
  - Things you say about yourself go on your profile; things said about a name are saved under that name until it is linked to someone. Names must belong to someone in the server, except when told straight to paruru, which starts a new profile for that name
  - Names link to people from conversation, from @mentions, or by the admin; a link merges that name's memories into the person
  - Jokes are kept and flagged so paruru brings them up playfully, never as fact
- **`!aboutme`** - Shows what paruru remembers about you (no arguments, only your own)
  - **Remove a memory...** - Dropdown that removes a memory right away (removing a name unlinks it)
  - **Add memory** - Opens a text box to add one yourself; memories you add can't be changed by other people's messages
  - **◀ ▶** - Pages when you have more than 25 memories
  - Only you can use the controls; also available in chat with `paruru, show me my memories`
- In chat, ask about someone (`paruru, where is ben going?`) and paruru looks up what she knows
- Requires the **Server Members Intent** enabled in the Discord Developer Portal

### Reminders
- **`!remindme <message> <time>`** - Schedule a reminder in the current channel
  - **Countdown**: `30m`, `2h15m`, `1d2h` (supports combinations of days, hours, minutes, and seconds)
  - **Datetime with timezone**: `YYYY-MM-DDTHH:MM[TZ]` (seconds are optional, e.g., `2026-07-25T16:00PDT` or `2026-09-12T09:30:00KST`)
  - **Supported Timezones**: 
    - Full ISO offsets (`Z` or `+00:00`)
    - Regional abbreviations mapped dynamically to geographical `ZoneInfo` standard locations (e.g., `PDT`/`PST` maps to `America/Los_Angeles`, `CEST`/`CET` to `Europe/Paris`, `JST` to `Asia/Tokyo`, etc.)
    - Fallback fixed hour offsets (`_FIXED_OFFSET_HOURS`) if specific timezone database entries are unavailable
  - **Recurring**: append `every <n>d|w|m|y` (days, weeks, months, years), e.g. `!remindme pay rent 2026-11-01T09:00PST every 1m`. The time is optional; without it the first reminder fires one interval from now (`!remindme water plants every 2w`). Monthly/yearly reminders on the 29th–31st fall back to the last day of shorter months without drifting.
  - Reminders are securely saved to the database and will be delivered even if the bot restarts.
- **`!timers`** - List the next 5 upcoming reminders across all channels, complete with an interactive Discord relative countdown timestamp, the original message, the target user, the channel location, recurrence, and reminder ID.
- **`!myreminders`** - List every reminder you've created, with its ID and recurrence
- **`!cancelreminder <id>`** - Cancel one of your own reminders by its ID (use this to stop a recurring reminder). IDs are random 6-character codes (e.g. `a1f41e`) shown when you create a reminder and in `!myreminders`

### Bot Deployment
- **`!update`** - Owner-only. Pulls the latest changes from git and restarts the bot service
  - Compares the commit hash before and after the pull; if nothing changed, reports "up to date" and skips the restart
  - Installs `requirements.txt` with the repository's `venv` Python only when that file changed; on GCP, the service should also launch with `venv/bin/python`. If installation fails or times out, the service is not restarted
  - Shows progress in an embed, with the old and new commit and a `git diff --stat` of changed files while the update runs; the final "Update complete" embed keeps the version and dependencies but drops the diffstat
  - When anything under `dashboard/` changed, installs `dashboard/requirements.txt` (only if it changed), runs `migrate` and `collectstatic`, and restarts `parurubot-dashboard.service` before the bot restarts. If any of these fail or time out, the bot is not restarted
  - Restarts the `parurubot.service` systemd unit via a scoped, passwordless `sudo systemctl restart` rule
  - Only usable by the Discord user ID set as `OWNER_ID` in `.env`; ignored silently for anyone else
  - Requires a sudoers rule (`/etc/sudoers.d/parurubot`) granting the bot's system user passwordless permission to restart only `parurubot.service` and `parurubot-dashboard.service`; the rule allows exactly those two restart commands:

    ```
    <user> ALL=(root) NOPASSWD: /usr/bin/systemctl restart parurubot.service, /usr/bin/systemctl restart parurubot-dashboard.service
    ```

## Admin dashboard

A Django admin site in `dashboard/` for editing memories, quotes, task lists, signup sheets and reminders from a browser. Edits are written to Postgres and a trigger notifies the bot, so the Discord messages update live. It listens on `127.0.0.1:8000` only and is not exposed publicly.

Saving a signup sheet page overwrites signups made in Discord while the page was open, so reload before editing a busy sheet.

To set it up, follow [Server setup](#server-setup-gcp-e2-micro) below. To open it, tunnel the port from your machine with `ssh -L 8000:localhost:8000 <instance>`, then visit `http://localhost:8000/admin/`.

If the dashboard step of `!update` fails, the pull has already advanced the checkout, so a retried `!update` reports "up to date" and does not restart the bot. Fix the dashboard, then restart both services by hand: `sudo systemctl restart parurubot-dashboard.service parurubot.service`.

## Server setup (GCP e2-micro)

The bot, Postgres and the dashboard all run on one e2-micro instance (1 GB RAM). Run these steps in order on a fresh instance; `<user>` is the system user the bot runs as and `<repo>` is the checkout path (the same value as `REPO_PATH` in `.env`).

1. **Add swap first.** GCP images have none, and installing the bot's dependencies can run a 1 GB machine out of memory:
   ```bash
   sudo fallocate -l 1G /swapfile
   sudo chmod 600 /swapfile
   sudo mkswap /swapfile
   sudo swapon /swapfile
   echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
   echo 'vm.swappiness=10' | sudo tee /etc/sysctl.d/99-swappiness.conf
   sudo sysctl --system
   ```
2. **Install Postgres** on the instance and create the database and role named in `DATABASE_URL`. Connect directly (no connection pooler): the dashboard's live updates rely on Postgres notifications. The role must be able to create tables, functions, triggers and the `dashboard` schema.
3. **Clone the repo to `<repo>` and set up the bot:**
   ```bash
   python3 -m venv venv
   venv/bin/pip install -r requirements.txt
   ```
4. **Configure.** Create `.env` as in [Installation](#installation), including `DJANGO_SECRET_KEY` and `REPO_PATH=<repo>`. `config.py` is gitignored, so copy it to the server by hand (and again whenever it changes; `!update` does not deploy it).
5. **Install the bot service** as `/etc/systemd/system/parurubot.service`:
   ```ini
   [Unit]
   Description=Parurubot
   After=network.target postgresql.service

   [Service]
   User=<user>
   WorkingDirectory=<repo>
   ExecStart=<repo>/venv/bin/python main.py
   Restart=on-failure

   [Install]
   WantedBy=multi-user.target
   ```
   Then add the sudoers rule from [Bot Deployment](#bot-deployment) to `/etc/sudoers.d/parurubot` (edit with `sudo visudo -f /etc/sudoers.d/parurubot`), and start the bot. Its first start creates the tables, the `dashboard` schema and the Postgres triggers:
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable --now parurubot
   ```
6. **Set up the dashboard** in its own virtual environment, with `.env` loaded:
   ```bash
   python3 -m venv dashboard/venv
   dashboard/venv/bin/pip install -r dashboard/requirements.txt
   set -a; . ./.env; set +a
   dashboard/venv/bin/python dashboard/manage.py migrate
   dashboard/venv/bin/python dashboard/manage.py collectstatic --noinput
   dashboard/venv/bin/python dashboard/manage.py createsuperuser
   ```
7. **Install the dashboard service.** Set `User=` and the paths in `deploy/parurubot-dashboard.service` to match the bot service, then:
   ```bash
   sudo cp deploy/parurubot-dashboard.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now parurubot-dashboard
   ```

After this, `!update` deploys both the bot and the dashboard.

**Memory.** The dashboard runs one gunicorn worker capped at 160 MB (`MemoryMax` in its unit file), and the kernel kills it before the bot or Postgres if memory runs out. The bot keeps at most 4 database connections. Check usage with `free -m` and `systemctl status parurubot parurubot-dashboard` (each shows its service's current memory).

## Configuration

### Personal Notes
- Place `.txt`, `.csv`, and `.json` files in the `notes/` folder
- Files are automatically indexed and searchable by the AI
- Supports both text content and structured CSV/JSON data

### System Prompts
- Customize the bot's personality and behavior in `config.py`
- Adjust the character limit (`CHAR_LIMIT`) and history size (`MAX_HISTORY`)
- Modify the system prompt for different AI behaviors

## Development

### Adding New Commands
1. Create a new cog in the `cogs/` folder
2. Inherit from `commands.Cog`
3. Add your command methods with the `@commands.command()` decorator
4. Include a `setup(bot)` function for cog loading
5. Cogs in `cogs/` are loaded automatically on startup (`load_cogs()` in `main.py`)

### Example Cog Structure
```python
from discord.ext import commands

class MyCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
    
    @commands.command(name="example", help="Example command")
    async def example(self, ctx):
        await ctx.send("Example response")

async def setup(bot):
    await bot.add_cog(MyCog(bot))
```

## Dependencies

- **discord.py** - Discord bot framework
- **google-genai** - Google Gemini AI integration
- **chromadb** - Vector database for notes
- **pandas** - CSV data processing
- **requests** - HTTP requests for the weather API and Google Sheet sync
- **python-dotenv** - Environment variable management
- **asyncpg** - PostgreSQL async driver (quotes, reminders, task lists, signup sheets)
- **sentence-transformers** - Text embedding models
- **tzdata** - Timezone data for reminder parsing

## Security Notes

- Never commit your `.env` file or API keys
- The `config.py` file is gitignored by default
- Personal notes in the `notes/` folder are indexed but not automatically shared
- Database credentials should be kept secure
- `OWNER_ID` gates the `!update` command; keep it in `.env` rather than hardcoded, since it controls who can trigger a git pull and service restart
- The sudoers rule for `!update` should be scoped to exactly `systemctl restart parurubot.service` and `systemctl restart parurubot-dashboard.service` — avoid granting broader sudo access to the bot's system user