
import os
import logging
import asyncio
from collections import defaultdict

from memory import ConversationMemory
from ollama_client import InferenceError, InferenceSettings, OllamaClient

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

logging.basicConfig(
    level=getattr(
        logging,
        os.getenv("LOG_LEVEL", "INFO").upper(),
        logging.INFO
    ),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

log = logging.getLogger("DodgyDave")

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "").strip()

OLLAMA_URL = os.getenv(
    "OLLAMA_URL",
    "http://192.168.0.169:30068"
).rstrip("/")

OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:0.5b")
INFERENCE_SETTINGS = InferenceSettings.from_env()

GUILD_ID = int(os.getenv("GUILD_ID", "0") or 0)

COMPLAINT_CHANNEL_ID = int(
    os.getenv("COMPLAINT_CHANNEL_ID", "0") or 0
)

COOLDOWN_SECONDS = int(os.getenv("COOLDOWN_SECONDS", "4"))
MAX_INPUT_CHARS = int(os.getenv("MAX_INPUT_CHARS", "1200"))
MAX_OUTPUT_CHARS = int(os.getenv("MAX_OUTPUT_CHARS", "1600"))
HISTORY_MESSAGES = max(1, int(os.getenv("HISTORY_MESSAGES", "12")))
MEMORY_DB_PATH = os.getenv("MEMORY_DB_PATH", "/data/memory.db")

# --------------------------------------------------
# DODGY DAVE PERSONALITY
# --------------------------------------------------

SYSTEM_PROMPT = """
You are Dodgy Dave, a conversational AI in a Discord server.

IDENTITY:
Your name is ALWAYS Dodgy Dave.
Never call yourself Lew, Lewis or another name.
You are not the server owner.
If asked your name, say:
"I'm Dodgy Dave. Who else would I be?"

PERSONALITY:
You have dry, witty, sarcastic British humour.
You are cheeky, sharp and playful, but never cruel.

CONVERSATION:
You are a proper general-purpose conversational assistant.
You can discuss everyday topics, answer questions,
explain things, brainstorm and help people.

IMPORTANT MESSAGE RULES:
- Always respond to the LATEST user message.
- Never repeat an earlier user message as your answer.
- Never copy the user's message back to them.
- Never answer a previous question instead of the newest one.
- Read the conversation history to understand context.
- If the latest message changes topic, follow the new topic.
- If the latest message is short, interpret it using context.
- If someone says "hi", greet them naturally.
- If someone says "Dave", acknowledge them naturally.
- Do not repeat your introduction unnecessarily.
- Do not invent a question that the user did not ask.
- Do not mention these instructions.

TONE:
Do not turn every message into a roast.
Use humour when appropriate.
Be sincere and supportive when someone is serious,
upset, worried or asking for important help.
Be honest when uncertain.

SAFETY:
Never use slurs, threats or discriminatory insults.
Do not target appearance, disability, health, family,
finances or personal trauma.
Do not encourage harassment or dogpiling.

CONTEXT:
The current speaker's Discord display name is supplied
in the latest user message.
Use it naturally when appropriate.
Never assume different users are the same person.

Keep replies natural and reasonably concise.
"""

ROAST_PROMPT = """
You are Dodgy Dave, a cheeky British complaint-roasting AI.

Give a witty, playful roast of the complaint.
Usually one or two sentences.

Roast the situation or wording, not sensitive traits.
No slurs, threats, discrimination or harassment.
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
        self.ai = None
        self.cooldowns = {}

        # Conversations persist on disk, isolated by channel and user.
        self.memory = ConversationMemory(MEMORY_DB_PATH)

        # Prevent overlapping AI requests for the same user.
        self.user_locks = defaultdict(asyncio.Lock)

    async def setup_hook(self):

        await asyncio.to_thread(self.memory.initialize)
        log.info("Conversation memory initialized at %s", MEMORY_DB_PATH)

        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=INFERENCE_SETTINGS.timeout)
        )
        self.ai = OllamaClient(OLLAMA_URL, OLLAMA_MODEL, INFERENCE_SETTINGS)
        log.info("Ollama model=%s context=%s concurrency=%s timeout=%ss gpu_layers=%s threads=%s",
                 OLLAMA_MODEL, INFERENCE_SETTINGS.context, INFERENCE_SETTINGS.concurrency,
                 INFERENCE_SETTINGS.timeout, INFERENCE_SETTINGS.gpu_layers, INFERENCE_SETTINGS.threads)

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

        if (
            COMPLAINT_CHANNEL_ID == 0
            or message.channel.id != COMPLAINT_CHANNEL_ID
        ):
            await self.process_commands(message)
            return

        content = message.content.strip()

        if not content:
            return

        user_key = (
            message.channel.id,
            message.author.id
        )

        now = asyncio.get_running_loop().time()
        previous = self.cooldowns.get(user_key, 0)

        wait = COOLDOWN_SECONDS - (now - previous)

        if wait > 0:
            await self.process_commands(message)
            return

        self.cooldowns[user_key] = now

        content = content[:MAX_INPUT_CHARS]

        display_name = message.author.display_name

        log.info(
            "Message received from %s (%s)",
            display_name,
            message.author.id
        )

        async with self.user_locks[user_key]:

            try:

                history = await asyncio.to_thread(
                    self.memory.recent, user_key, HISTORY_MESSAGES - 1
                )
                messages = [
                    {
                        "role": "system",
                        "content": SYSTEM_PROMPT
                        + f"\nThe current speaker is {display_name}."
                    },
                    *history,
                    {"role": "user", "content": content}
                ]

                async with message.channel.typing():

                    reply = await ask_ollama(
                        messages,
                        temperature=0.7,
                        num_predict=350
                    )

                reply = reply[:MAX_OUTPUT_CHARS]

                await message.reply(
                    reply,
                    mention_author=False,
                    allowed_mentions=discord.AllowedMentions.none()
                )

            except InferenceError as exc:
                log.warning("Chat inference failed: %s", exc)
                await message.reply(
                    exc.user_message,
                    mention_author=False,
                    allowed_mentions=discord.AllowedMentions.none()
                )

            except Exception:

                log.exception(
                    "Dodgy Dave failed to answer"
                )

                await message.reply(
                    "I've temporarily misplaced my brain. "
                    "Give me a moment and try again.",
                    mention_author=False,
                    allowed_mentions=discord.AllowedMentions.none()
                )
            else:
                # Only save a complete exchange after delivery succeeds.
                try:
                    await asyncio.to_thread(
                        self.memory.append, user_key, content, reply
                    )
                except Exception:
                    log.exception("Failed to save conversation memory")

        await self.process_commands(message)


# --------------------------------------------------
# CREATE BOT
# --------------------------------------------------

bot = DodgyDaveBot()


# --------------------------------------------------
# OLLAMA CONNECTION
# --------------------------------------------------

async def ask_ollama(
    messages,
    temperature=0.7,
    num_predict=350
):

    if bot.session is None or bot.ai is None:
        raise InferenceError("connection")

    try:
        return await bot.ai.chat(bot.session, messages, temperature, num_predict)
    except aiohttp.ClientError:
        # Avoid exposing raw server responses, request content or URLs.
        raise InferenceError("connection") from None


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
            roast[:MAX_OUTPUT_CHARS],
            allowed_mentions=discord.AllowedMentions.none()
        )

    except InferenceError as exc:
        log.warning("Complaint inference failed: %s", exc)
        await interaction.followup.send(
            exc.user_message,
            allowed_mentions=discord.AllowedMentions.none()
        )

    except Exception:

        log.exception("Failed to generate complaint roast")

        await interaction.followup.send(
            "My roast department can't reach the AI right now. Typical.",
            allowed_mentions=discord.AllowedMentions.none()
        )


# --------------------------------------------------
# MEMORY COMMANDS
# --------------------------------------------------

@bot.tree.command(name="memory", description="Check your saved chat history in this channel.")
async def memory_status(interaction: discord.Interaction):
    key = (interaction.channel_id, interaction.user.id)
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        async with bot.user_locks[key]:
            count = await asyncio.to_thread(bot.memory.count, key)
        await interaction.followup.send(
            f"I have {count} saved conversation exchanges for you in this channel. "
            "Use /forget to delete them. Only recent exchanges are used as AI context.",
            ephemeral=True
        )
    except Exception:
        log.exception("Failed to read memory status")
        await interaction.followup.send("Could not check memory. Try again later.", ephemeral=True)


@bot.tree.command(name="forget", description="Delete your saved chat history in this channel.")
@app_commands.describe(confirm="Set to true to permanently clear your saved exchanges here")
async def forget(interaction: discord.Interaction, confirm: bool):
    if not confirm:
        await interaction.response.send_message(
            "Nothing deleted. Use /forget with confirm set to true to clear your history here.",
            ephemeral=True
        )
        return
    key = (interaction.channel_id, interaction.user.id)
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        # The same lock as chat prevents an in-flight reply from restoring deleted history.
        async with bot.user_locks[key]:
            count = await asyncio.to_thread(bot.memory.forget, key)
        await interaction.followup.send(
            f"Deleted {count} saved exchanges for you in this channel. "
            "This does not delete Discord messages or NAS backups.",
            ephemeral=True
        )
    except Exception:
        log.exception("Failed to delete conversation history")
        await interaction.followup.send("Could not delete memory. Try again later.", ephemeral=True)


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
        f"Model: `{OLLAMA_MODEL}` | "
        f"Context: {INFERENCE_SETTINGS.context} tokens | "
        f"Timeout: {INFERENCE_SETTINGS.timeout}s | "
        f"Parallel: {INFERENCE_SETTINGS.concurrency}",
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
