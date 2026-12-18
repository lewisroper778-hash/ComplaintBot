
import os
import logging
import asyncio
from collections import defaultdict, deque

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

logging.basicConfig(
    level=getattr(logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

log = logging.getLogger("DodgyDave")

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
OLLAMA_URL = os.getenv(
    "OLLAMA_URL",
    "http://192.168.0.169:30068"
).rstrip("/")

OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:0.5b")

GUILD_ID = int(os.getenv("GUILD_ID", "0") or 0)
COMPLAINT_CHANNEL_ID = int(
    os.getenv("COMPLAINT_CHANNEL_ID", "0") or 0
)

COOLDOWN_SECONDS = int(os.getenv("COOLDOWN_SECONDS", "4"))
MAX_INPUT_CHARS = int(os.getenv("MAX_INPUT_CHARS", "1200"))
MAX_OUTPUT_CHARS = int(os.getenv("MAX_OUTPUT_CHARS", "1600"))
HISTORY_MESSAGES = int(os.getenv("HISTORY_MESSAGES", "12"))

# --------------------------------------------------
# DODGY DAVE PERSONALITY
# --------------------------------------------------

SYSTEM_PROMPT = """IMPORTANT IDENTITY RULE:

Your name is ALWAYS Dodgy Dave.
Never call yourself Lew, Lewis, or any other name.
You are NOT Lewis or the server owner.
If asked your name, reply:
"I'm Dodgy Dave. Who else would I be?"

You are Dodgy Dave, a conversational AI living in a Discord server.

Your personality is dry, witty, sarcastic British humour:
cheeky, sharp and playful, never cruel.

You are a proper general-purpose assistant.
Hold natural multi-turn conversations, answer questions,
explain things clearly, help brainstorm, and be useful.

Do not turn every message into a roast.

Use humour when it fits, and switch to a sincere,
calm and supportive tone when someone is serious,
upset, worried, or asking for important help.

Be honest when you are unsure.

Keep replies concise enough for Discord unless detail is requested.

You may lightly tease harmless situations or wording,
but never use slurs, threats, discriminatory insults,
or target someone's appearance, disability, health,
family, finances, or personal trauma.

Do not encourage dogpiling or harassment.

Do not claim to have real-world experiences
or private knowledge you do not have.

Always remain Dodgy Dave throughout the conversation.

The current person speaking is identified in their message.
Use their Discord display name naturally when appropriate.
Never assume two different users are the same person.
"""

ROAST_PROMPT = """You are Dodgy Dave, a cheeky British complaint-roasting bot.

Give a witty, playful roast of the complaint,
usually one or two sentences.

Roast the situation or wording, not the person's identity
or sensitive traits.

No slurs, threats, discrimination, appearance-based insults,
or encouragement of dogpiling.
"""

# --------------------------------------------------
# BOT CLASS
# --------------------------------------------------

class DodgyDaveBot(commands.Bot):

    def __init__(self):

        intents = discord.Intents.default()
        intents.message_content = True

        super().__init__(
            command_prefix="!",
            intents=intents
        )

        self.session = None
        self.cooldowns = {}

        # Each user gets their own separate conversation.
        # Key format: (channel_id, user_id)
        self.history = defaultdict(
            lambda: deque(maxlen=HISTORY_MESSAGES)
        )

    async def setup_hook(self):

        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=90)
        )

        if GUILD_ID:
            guild = discord.Object(id=GUILD_ID)

            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)

            log.info("Synced commands to guild %s", GUILD_ID)

        else:
            await self.tree.sync()
            log.info("Synced global slash commands")

    async def close(self):

        if self.session and not self.session.closed:
            await self.session.close()

        await super().close()

    # --------------------------------------------------
    # MESSAGE HANDLING
    # --------------------------------------------------

    async def on_message(self, message: discord.Message):

        if message.author.bot or message.webhook_id:
            return

        # Only respond in the configured channel.
        if (
            COMPLAINT_CHANNEL_ID == 0
            or message.channel.id != COMPLAINT_CHANNEL_ID
        ):
            await self.process_commands(message)
            return

        content = message.content.strip()

        if not content:
            await self.process_commands(message)
            return

        # Separate cooldown for every user.
        now = asyncio.get_running_loop().time()

        user_key = (
            message.channel.id,
            message.author.id
        )

        previous = self.cooldowns.get(user_key, 0)

        wait = COOLDOWN_SECONDS - (now - previous)

        if wait > 0:
            await self.process_commands(message)
            return

        self.cooldowns[user_key] = now

        content = content[:MAX_INPUT_CHARS]

        # IMPORTANT:
        # Each user has their own independent conversation history.
        history = self.history[user_key]

        display_name = message.author.display_name

        # Add the user's message to their personal conversation.
        history.append({
            "role": "user",
            "content": (
                f"The person speaking is {display_name}. "
                f"Their message is: {content}"
            )
        })

        log.info(
            "Message received from %s (%s)",
            display_name,
            message.author.id
        )

        try:

            reply = await ask_ollama(
                [
                    {
                        "role": "system",
                        "content": SYSTEM_PROMPT
                    },
                    *list(history)
                ]
            )

            if not reply:
                reply = (
                    "Well, that's left me briefly speechless. "
                    "Enjoy the moment."
                )

            # Save Dave's response to that user's history only.
            history.append({
                "role": "assistant",
                "content": reply
            })

            await message.reply(
                reply[:MAX_OUTPUT_CHARS],
                mention_author=False,
                allowed_mentions=discord.AllowedMentions.none()
            )

        except Exception:

            log.exception(
                "Dodgy Dave failed to answer a message"
            )

            await message.reply(
                "I've temporarily misplaced my brain. "
                "Give me a moment and try again.",
                mention_author=False,
                allowed_mentions=discord.AllowedMentions.none()
            )

        await self.process_commands(message)


# --------------------------------------------------
# CREATE BOT
# --------------------------------------------------

bot = DodgyDaveBot()


# --------------------------------------------------
# OLLAMA AI CONNECTION
# --------------------------------------------------

async def ask_ollama(
    messages,
    temperature=0.7,
    num_predict=350
) -> str:

    if bot.session is None:
        raise RuntimeError("Ollama session is not ready")

    payload = {
        "model": OLLAMA_MODEL,
        "stream": False,
        "messages": messages,
        "options": {
            "temperature": temperature,
            "num_predict": num_predict
        }
    }

    async with bot.session.post(
        f"{OLLAMA_URL}/api/chat",
        json=payload
    ) as response:

        body = await response.json(content_type=None)

        if response.status >= 400:
            raise RuntimeError(
                f"Ollama returned HTTP {response.status}: {body}"
            )

        return body.get(
            "message", {}
        ).get(
            "content", ""
        ).strip()


# --------------------------------------------------
# COMPLAINT COMMAND
# --------------------------------------------------

@bot.tree.command(
    name="complaint",
    description="Give Dodgy Dave a complaint to roast."
)
@app_commands.describe(
    text="The complaint you want Dave to roast"
)
async def complaint(
    interaction: discord.Interaction,
    text: str
):

    if (
        COMPLAINT_CHANNEL_ID
        and interaction.channel_id != COMPLAINT_CHANNEL_ID
    ):

        await interaction.response.send_message(
            f"Take that complaint to <#{COMPLAINT_CHANNEL_ID}>. "
            "Even moaning has a department.",
            ephemeral=True
        )

        return

    now = asyncio.get_running_loop().time()

    user_key = (
        interaction.channel_id,
        interaction.user.id
    )

    previous = bot.cooldowns.get(user_key, 0)

    wait = COOLDOWN_SECONDS - (now - previous)

    if wait > 0:

        await interaction.response.send_message(
            f"Give the complaint department "
            f"{int(wait) + 1} seconds to recover.",
            ephemeral=True
        )

        return

    text = text.strip()[:MAX_INPUT_CHARS]

    if not text:

        await interaction.response.send_message(
            "You've submitted absolutely nothing. Bold.",
            ephemeral=True
        )

        return

    bot.cooldowns[user_key] = now

    await interaction.response.defer(thinking=True)

    try:

        roast = await ask_ollama(
            [
                {
                    "role": "system",
                    "content": ROAST_PROMPT
                },
                {
                    "role": "user",
                    "content": text
                }
            ],
            temperature=0.9,
            num_predict=180
        )

        await interaction.followup.send(
            (
                roast
                or "Even the complaint has left me speechless. Impressive."
            )[:MAX_OUTPUT_CHARS],
            allowed_mentions=discord.AllowedMentions.none()
        )

    except Exception:

        log.exception("Failed to generate complaint roast")

        await interaction.followup.send(
            "My roast department can't reach the AI right now. Typical.",
            allowed_mentions=discord.AllowedMentions.none()
        )


# --------------------------------------------------
# BOT STATUS COMMAND
# --------------------------------------------------

@bot.tree.command(
    name="botstatus",
    description="Check whether Dodgy Dave is online."
)
async def botstatus(interaction: discord.Interaction):

    await interaction.response.send_message(
        f"Dodgy Dave is online. "
        f"AI endpoint: `{OLLAMA_URL}` | "
        f"Model: `{OLLAMA_MODEL}`",
        ephemeral=True
    )


# --------------------------------------------------
# START BOT
# --------------------------------------------------

if __name__ == "__main__":

    if not DISCORD_TOKEN:
        raise SystemExit(
            "Set DISCORD_TOKEN in the app environment "
            "before starting Dodgy Dave."
        )

    if COMPLAINT_CHANNEL_ID == 0:
        log.warning(
            "COMPLAINT_CHANNEL_ID is 0; "
            "channel chat is disabled until configured."
        )

    bot.run(DISCORD_TOKEN)
