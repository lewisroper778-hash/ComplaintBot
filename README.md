# ComplaintBot

A Discord conversational and complaint-roasting bot that uses your existing Ollama server.

## Important: this package does not install Ollama

It connects to the Ollama service already running on your network:
- URL: `http://192.168.0.169:30068`
- Model: `qwen2.5:0.5b`

Change `OLLAMA_URL` if your NAS address or published Ollama port changes. Keep Ollama on your trusted LAN; do not expose its API directly to the public internet.

## 1. Create the Discord bot

1. Open the Discord Developer Portal: https://discord.com/developers/applications
2. Create an application named `ComplaintBot`.
3. Open **Bot** and create/reset its bot token. Copy it privately.
4. Under **OAuth2 → URL Generator**, select `bot` and `applications.commands`.
5. Give it the `Send Messages` permission, then use the generated URL to invite it to your server.
6. Do not share the bot token or commit it to Git.

## 2. Configure

Copy `.env.example` to `.env` and add your Discord bot token.

Set:
- `OLLAMA_URL=http://192.168.0.169:30068`
- `OLLAMA_MODEL=qwen2.5:0.5b`

Optional: set `GUILD_ID` to your Discord server ID while testing. Set `COMPLAINT_CHANNEL_ID` to enable conversational chat in that channel and restrict /complaint to it. With `0`, conversational chat is disabled and /complaint is unrestricted.

## 3. Persistent conversation memory

On TrueNAS, mount your dedicated dataset (for example `/mnt/<pool>/dodgydave`) as a writable Host Path at `/data` **in the ComplaintBot container**, not Ollama. The bot creates `/data/memory.db` automatically on startup. Ensure the bot process can write to the directory. Startup fails if the database cannot be initialized.

For Compose, the default bind mount is `./data:/data`; set `MEMORY_HOST_PATH` in your local .env to the dataset's absolute host path instead. `MEMORY_DB_PATH` defaults to `/data/memory.db` and can be overridden for local development. Keep the same mount across rebuilds and updates.

Successful conversational exchanges are retained on disk, segregated by Discord channel ID and user ID. Only the most recent complete exchanges within the configured `HISTORY_MESSAGES` budget are passed to Ollama, plus the latest message. Older exchanges are retained but are not searched or added to the prompt. /complaint remains standalone and does not save its text into chat history. Pre-upgrade in-RAM history cannot be migrated after a restart.

**Privacy:** Tell members of the configured chat channel that their AI conversations are saved on your NAS until deleted. Replies are visible in Discord; do not share secrets. Restrict filesystem access to trusted administrators, and never commit the database or its backups to Git. /memory and /forget are private interaction replies and apply only to the invoking user's history in the current channel. They do not delete Discord messages or copies in snapshots/backups. SQLite secure_delete is enabled for logical deletion; this does not guarantee removal from storage snapshots or physical media.

For backups, use a TrueNAS dataset snapshot or SQLite's backup API; do not copy a live database file alone while writes are in progress. Configure backup retention separately in TrueNAS. No automatic backup schedule is installed by the bot.

## 4. Run with Docker Compose

On a Linux machine or supported TrueNAS app environment with Docker Compose available, put the project files in one folder and run:

```sh
docker compose up -d --build
docker compose logs -f complaintbot
```

This compose file deliberately contains only ComplaintBot. It reuses your existing Ollama service and does not create a second Ollama container.

## 5. Discord commands

- `/complaint text:<your complaint>` — generate a roast.
- `/botstatus` — show bot and AI endpoint status.
- `/memory` — privately show how many conversation exchanges you have saved in this channel.
- `/forget confirm:true` — delete your own saved exchanges in this channel (requires confirmation).

Global slash-command registration can take a little while. Setting `GUILD_ID` makes testing commands appear faster in that server.

## 6. Tests

Run `python -m unittest discover -s tests -v` from the project directory. These database tests use temporary files and do not need a Discord token or Ollama instance.

## Troubleshooting

- If the bot cannot reach Ollama, test `http://192.168.0.169:30068/api/tags` from the machine/container network where ComplaintBot runs.
- If that address works on your PC but not inside the bot container, check TrueNAS app networking and firewall rules. Do not make Ollama publicly accessible to fix this.
- If Discord commands do not appear, confirm the bot was invited with the `applications.commands` scope and check the container logs.
