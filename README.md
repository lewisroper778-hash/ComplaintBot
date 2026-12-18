# ComplaintBot

A Discord slash-command bot that uses your existing Ollama server to produce short, sarcastic complaint roasts.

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

Optional: set `GUILD_ID` to your Discord server ID while testing. Set `COMPLAINT_CHANNEL_ID` to a channel ID to restrict use to one channel; leave it as `0` to allow any channel.

## 3. Run with Docker Compose

On a Linux machine or supported TrueNAS app environment with Docker Compose available, put the project files in one folder and run:

```sh
docker compose up -d --build
docker compose logs -f complaintbot
```

This compose file deliberately contains only ComplaintBot. It reuses your existing Ollama service and does not create a second Ollama container.

## 4. Discord commands

- `/complaint text:<your complaint>` — generate a roast.
- `/botstatus` — show bot and AI endpoint status.

Global slash-command registration can take a little while. Setting `GUILD_ID` makes testing commands appear faster in that server.

## Troubleshooting

- If the bot cannot reach Ollama, test `http://192.168.0.169:30068/api/tags` from the machine/container network where ComplaintBot runs.
- If that address works on your PC but not inside the bot container, check TrueNAS app networking and firewall rules. Do not make Ollama publicly accessible to fix this.
- If Discord commands do not appear, confirm the bot was invited with the `applications.commands` scope and check the container logs.
