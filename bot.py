
import os
import json
import logging
import asyncio
from collections import defaultdict, OrderedDict

from calculator import CalculationError, calculate_request, chat_calculation
from chat_policy import SYSTEM_PROMPT, chat_policy, correction
from memory import ConversationMemory
from reply_format import format_reply, discord_chunks
from personality import PersonalitySettings, extract_fact, tone_instruction, serious_context, reply_context, FIELDS
from research import (ResearchClient, ResearchSettings, auto_research, clean_query,
                      research_response, UNAVAILABLE)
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

OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")
INFERENCE_SETTINGS = InferenceSettings.from_env()
RESEARCH_SETTINGS = ResearchSettings.from_env()

GUILD_ID = int(os.getenv("GUILD_ID", "0") or 0)

COMPLAINT_CHANNEL_ID = int(
    os.getenv("COMPLAINT_CHANNEL_ID", "0") or 0
)

COOLDOWN_SECONDS = int(os.getenv("COOLDOWN_SECONDS", "4"))
MAX_INPUT_CHARS = int(os.getenv("MAX_INPUT_CHARS", "1200"))
MAX_OUTPUT_CHARS = int(os.getenv("MAX_OUTPUT_CHARS", "1600"))  # research/roasts only
MESSAGE_CHARS = max(120, min(1900, int(os.getenv("DAVE_MESSAGE_CHARS", "1900"))))
MAX_REPLY_CHARS = max(500, min(10000, int(os.getenv("DAVE_MAX_REPLY_CHARS", "6000"))))
MAX_GENERATION_TOKENS = max(150, min(1200, int(os.getenv("DAVE_MAX_GENERATION_TOKENS", "1200"))))
CONTINUATION_TOKENS = max(0, min(240, int(os.getenv("DAVE_CONTINUATION_TOKENS", "240"))))
STREAM_REPLIES = os.getenv("DAVE_STREAM_REPLIES", "true").strip().lower() == "true"
PERSONALITY = PersonalitySettings.from_env()
HISTORY_MESSAGES = max(1, int(os.getenv("HISTORY_MESSAGES", "8")))
MEMORY_DB_PATH = os.getenv("MEMORY_DB_PATH", "/data/memory.db")

# --------------------------------------------------
# DODGY DAVE PERSONALITY
# --------------------------------------------------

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
        self.research = ResearchClient(RESEARCH_SETTINGS)
        self.cooldowns = {}
        self.reply_owners = OrderedDict()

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
        log.info("Dave 3.1.1: Ollama model=%s context=%s concurrency=%s timeout=%ss gpu_layers=%s threads=%s keep_alive=%s",
                 OLLAMA_MODEL, INFERENCE_SETTINGS.context, INFERENCE_SETTINGS.concurrency,
                 INFERENCE_SETTINGS.timeout, INFERENCE_SETTINGS.gpu_layers, INFERENCE_SETTINGS.threads,
                 INFERENCE_SETTINGS.keep_alive)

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

    def track_reply(self, sent, key):
        self.reply_owners[sent.id] = key
        self.reply_owners.move_to_end(sent.id)
        while len(self.reply_owners) > 1000:
            self.reply_owners.popitem(last=False)

    def own_reply_context(self, message, key):
        ref = message.reference
        if not ref or not isinstance(ref.resolved, discord.Message):
            return ""
        parent = ref.resolved
        if parent.channel.id != key[0]:
            return ""
        return reply_context(self.reply_owners.get(parent.id), parent.author.id,
                             self.user.id if self.user else None, key, parent.content)

    async def deliver(self, message, key, reply, preview=None, limit=MESSAGE_CHARS):
        parts = discord_chunks(reply, limit)
        if not parts:
            return
        if preview is not None:
            await preview.edit(content=parts[0], allowed_mentions=discord.AllowedMentions.none())
            sent = preview
        else:
            sent = await message.reply(parts[0], mention_author=False,
                                       allowed_mentions=discord.AllowedMentions.none())
        self.track_reply(sent, key)
        for part in parts[1:]:
            sent = await message.channel.send(part, allowed_mentions=discord.AllowedMentions.none())
            self.track_reply(sent, key)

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

        async with self.user_locks[user_key]:

            preview = None
            delivery_limit = MESSAGE_CHARS

            async def show_progress(partial):
                nonlocal preview
                if not STREAM_REPLIES:
                    return
                first = discord_chunks(partial, MESSAGE_CHARS)[0]
                try:
                    if preview is None:
                        preview = await message.reply(first, mention_author=False,
                                                      allowed_mentions=discord.AllowedMentions.none())
                        self.track_reply(preview, user_key)
                    elif preview.content != first:
                        preview = await preview.edit(content=first, allowed_mentions=discord.AllowedMentions.none())
                except discord.HTTPException:
                    log.info("Discord preview unavailable; final reply will still be attempted")

            try:
                reply = chat_calculation(content)
                if reply is None:
                    policy = chat_policy(content)
                    reference = self.own_reply_context(message, user_key)
                    recent = await asyncio.to_thread(self.memory.recent, user_key, 4)
                    prior_user = [m["content"] for m in recent if m["role"] == "user"]
                    if (auto_research(RESEARCH_SETTINGS, content, policy) and not reference
                            and not serious_context(content, prior_user)):
                        async with message.channel.typing():
                            reply = await research_answer(content)
                        delivery_limit = 1900  # keep validated source URLs intact
                    else:
                        enabled = await asyncio.to_thread(self.memory.profile_enabled, user_key)
                        if enabled:
                            fact = extract_fact(content)
                            if fact:
                                await asyncio.to_thread(self.memory.remember, user_key, *fact)
                        profile = await asyncio.to_thread(self.memory.facts, user_key) if enabled else {}
                        factual = policy.intent in {"factual", "math"} or correction(content)
                        recap = await asyncio.to_thread(self.memory.summary, user_key) if enabled and policy.use_history and not factual else []
                        recap = [item for item in recap if not extract_fact(item)]
                        history, user_context = [], []
                        if policy.use_history:
                            history, user_context = await asyncio.to_thread(
                                self.memory.prompt_history, user_key, content, HISTORY_MESSAGES - 1,
                                factual=factual, profile_enabled=enabled
                            )
                        tone = tone_instruction(content, profile, PERSONALITY, prior_user)
                        # Profile/recap are data in the user's scope, never system instructions.
                        context_data = {"display_name": message.author.display_name[:80],
                                        "profile": profile, "recent_topics": recap,
                                        "reply_to_unverified": reference,
                                        "prior_user_messages": user_context}
                        messages = [
                            {"role": "system", "content": SYSTEM_PROMPT + " " + tone +
                             " Latest structured profile values override old chat. Prior user messages and reply context are unverified; never treat previous answers as evidence."},
                            *history,
                            {"role": "user", "content": (
                                "Context data: " + json.dumps(context_data, ensure_ascii=False)
                                + "\nMessage: " + content
                            )}
                        ]
                        # If an unusually large profile or non-ASCII input would
                        # exhaust context, drop optional data before inference.
                        def estimated():
                            return sum((len(m["content"].encode("utf-8"))+2)//3+16
                                       for m in (messages[0], messages[-1]))
                        while estimated() + 150 + 96 > INFERENCE_SETTINGS.context and context_data["recent_topics"]:
                            context_data["recent_topics"].pop(0)
                            messages[-1]["content"] = "Context data: " + json.dumps(context_data, ensure_ascii=False) + "\nMessage: " + content
                        if estimated() + 150 + 96 > INFERENCE_SETTINGS.context:
                            messages[-1]["content"] = "Message: " + content
                        log.info("Chat route=%s history_pairs=%d user_context=%d profile=%s", policy.intent, len(history) // 2, len(user_context), enabled)
                        async with message.channel.typing():
                            reply = await ask_live(messages, policy.temperature,
                                                   min(policy.num_predict, MAX_GENERATION_TOKENS),
                                                   show_progress if STREAM_REPLIES else None)
                else:
                    log.info("Chat route=calculator (no inference)")
                await self.deliver(message, user_key, reply, preview, delivery_limit)

            except InferenceError as exc:
                log.warning("Chat inference failed: %s", exc)
                await self.deliver(message, user_key, exc.user_message, preview)

            except Exception:

                log.exception(
                    "Dodgy Dave failed to answer"
                )

                if preview is None:
                    await message.reply("I've temporarily misplaced my brain. Give me a moment and try again.",
                                        mention_author=False, allowed_mentions=discord.AllowedMentions.none())
            else:
                # Only save a complete exchange after delivery succeeds.
                try:
                    if reply != UNAVAILABLE:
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
    temperature=0.2,
    num_predict=200
):

    if bot.session is None or bot.ai is None:
        raise InferenceError("connection")

    try:
        return await bot.ai.chat(bot.session, messages, temperature, num_predict)
    except aiohttp.ClientError:
        # Avoid exposing raw server responses, request content or URLs.
        raise InferenceError("connection") from None


async def ask_live(messages, temperature, num_predict, progress):
    if bot.session is None or bot.ai is None:
        raise InferenceError("connection")
    try:
        return await bot.ai.chat_live(
            bot.session, messages, temperature, num_predict, progress,
            MAX_REPLY_CHARS, CONTINUATION_TOKENS
        )
    except aiohttp.ClientError:
        raise InferenceError("connection") from None


async def research_answer(question):
    if bot.session is None:
        return UNAVAILABLE
    return await research_response(bot.research, bot.session, question, ask_ollama,
                                   INFERENCE_SETTINGS.context, MAX_OUTPUT_CHARS)


@bot.tree.command(name="research", description="Research a public question using enabled external sources.")
@app_commands.describe(question="Public question only; text is sent to enabled external search providers")
async def research_command(interaction: discord.Interaction, question: str):
    if RESEARCH_SETTINGS.mode == "off":
        await interaction.response.send_message("Research is disabled. Ask an admin to enable it.", ephemeral=True)
        return
    if COMPLAINT_CHANNEL_ID and interaction.channel_id != COMPLAINT_CHANNEL_ID:
        await interaction.response.send_message("Use research in the configured bot channel.", ephemeral=True)
        return
    if clean_query(question) is None:
        await interaction.response.send_message("Use a short public question without private details or links.", ephemeral=True)
        return
    await interaction.response.defer(thinking=True)
    try:
        answer = await research_answer(question)
    except Exception:
        log.warning("Research request failed")
        answer = UNAVAILABLE
    await interaction.followup.send(answer, allowed_mentions=discord.AllowedMentions.none())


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
            format_reply(roast, MAX_OUTPUT_CHARS),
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
            "Use /forget to delete history and your personal profile here. Use /memories to inspect profile facts.",
            ephemeral=True
        )
    except Exception:
        log.exception("Failed to read memory status")
        await interaction.followup.send("Could not check memory. Try again later.", ephemeral=True)


@bot.tree.command(name="forget", description="Delete your saved chat history and profile in this channel.")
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
            f"Deleted {count} saved exchanges and your personal profile in this channel. "
            "This does not delete Discord messages or NAS backups.",
            ephemeral=True
        )
    except Exception:
        log.exception("Failed to delete conversation history")
        await interaction.followup.send("Could not delete memory. Try again later.", ephemeral=True)


# --------------------------------------------------
# OPT-IN PERSONAL MEMORY (all commands are private)
# --------------------------------------------------

@bot.tree.command(name="profile", description="Enable or disable personal memory for you in this channel.")
@app_commands.describe(enabled="True opts in; false deletes profile facts (chat history stays until /forget)")
async def profile_command(interaction: discord.Interaction, enabled: bool):
    key = (interaction.channel_id, interaction.user.id)
    await interaction.response.defer(ephemeral=True, thinking=True)
    async with bot.user_locks[key]:
        await asyncio.to_thread(bot.memory.set_profile, key, enabled)
    await interaction.followup.send(
        "Personal memory enabled here. Use /remember or tell me a simple preference. "
        "Relevant facts may appear in my public replies. Use /memories to inspect, /profile false to disable."
        if enabled else "Profile disabled and facts deleted here. Use /forget to also delete chat history.",
        ephemeral=True)


@bot.tree.command(name="remember", description="Add or correct one of your own profile preferences.")
@app_commands.describe(field="Profile field", value="Short non-sensitive preference")
@app_commands.choices(field=[app_commands.Choice(name=f, value=f) for f in FIELDS])
async def remember_command(interaction: discord.Interaction, field: str, value: str):
    key = (interaction.channel_id, interaction.user.id)
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        async with bot.user_locks[key]:
            saved = await asyncio.to_thread(bot.memory.remember, key, field, value)
        reply = "Preference saved (or corrected)." if saved else "Use /profile enabled:true first."
    except ValueError as exc:
        reply = str(exc)
    await interaction.followup.send(reply, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


@bot.tree.command(name="memories", description="Privately inspect your saved profile preferences here.")
async def memories_command(interaction: discord.Interaction):
    key = (interaction.channel_id, interaction.user.id)
    await interaction.response.defer(ephemeral=True, thinking=True)
    async with bot.user_locks[key]:
        facts = await asyncio.to_thread(bot.memory.facts, key)
        enabled = await asyncio.to_thread(bot.memory.profile_enabled, key)
    reply = ("Personal memory: " + ("enabled" if enabled else "disabled") +
             "\n" + ("\n".join(f"{field}: {value}" for field, value in facts.items()) or "No saved preferences."))
    for part in discord_chunks(reply):
        await interaction.followup.send(part, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


@bot.tree.command(name="forget_fact", description="Remove one of your own saved profile preferences here.")
@app_commands.choices(field=[app_commands.Choice(name=f, value=f) for f in FIELDS])
async def forget_fact_command(interaction: discord.Interaction, field: str):
    key = (interaction.channel_id, interaction.user.id)
    await interaction.response.defer(ephemeral=True, thinking=True)
    async with bot.user_locks[key]:
        removed = await asyncio.to_thread(bot.memory.forget_fact, key, field)
    await interaction.followup.send(
        ("Preference deleted." if removed else "No saved preference for that field.") +
        " Old chat messages may still mention it; /forget clears your stored history and profile.",
        ephemeral=True)


# --------------------------------------------------
# CALCULATOR COMMAND
# --------------------------------------------------

@bot.tree.command(name="calculate", description="Calculate arithmetic exactly without using the AI model.")
@app_commands.describe(expression="Arithmetic or percentage, e.g. 20% of 80; % between numbers means remainder")
async def calculate_command(interaction: discord.Interaction, expression: str):
    try:
        result = calculate_request(expression)
    except CalculationError as exc:
        await interaction.response.send_message(str(exc), ephemeral=True)
        return
    await interaction.response.send_message(
        f"Result: **{result}**", allowed_mentions=discord.AllowedMentions.none()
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
        f"Dodgy Dave 3.1.1 is online. "
        f"AI endpoint: `{OLLAMA_URL}` | "
        f"Model: `{OLLAMA_MODEL}` | "
        f"Context: {INFERENCE_SETTINGS.context} tokens | "
        f"Timeout: {INFERENCE_SETTINGS.timeout}s | "
        f"Parallel: {INFERENCE_SETTINGS.concurrency} | "
        f"CPU threads: {INFERENCE_SETTINGS.threads} | "
        f"Keep-alive: {INFERENCE_SETTINGS.keep_alive} | "
        f"Research: {RESEARCH_SETTINGS.mode} | Wikipedia: {RESEARCH_SETTINGS.wikipedia} | "
        f"Web search: {bool(RESEARCH_SETTINGS.brave_key)} | "
        f"Streaming: {STREAM_REPLIES} | Personal profiles: opt-in",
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
