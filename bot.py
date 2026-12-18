import os
import logging
import asyncio
import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

logging.basicConfig(
    level=getattr(logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("ComplaintBot")

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://192.168.0.169:30068").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:0.5b")
GUILD_ID = int(os.getenv("GUILD_ID", "0") or 0)
COMPLAINT_CHANNEL_ID = int(os.getenv("COMPLAINT_CHANNEL_ID", "0") or 0)
COOLDOWN_SECONDS = int(os.getenv("COOLDOWN_SECONDS", "25"))
MAX_INPUT_CHARS = int(os.getenv("MAX_INPUT_CHARS", "700"))
MAX_OUTPUT_CHARS = int(os.getenv("MAX_OUTPUT_CHARS", "650"))

SYSTEM_PROMPT = """You are ComplaintBot, a savage but funny Discord complaint-roasting bot.
Your job is to roast the wording, drama, assumptions, or situation in a complaint — do not solve it.
Be witty, concise, technically literate, and varied. Usually answer in one or two sentences.
For technology complaints, distinguish speed from reliability, latency, jitter, packet loss,
Wi-Fi signal, interference, router problems, and ISP issues where relevant. Do not confidently
diagnose a fault from insufficient information; make the joke without pretending certainty.
Keep humour playful: no slurs, threats, discriminatory insults, or attacks on appearance,
disability, health, family, finances, or personal trauma. Do not encourage dogpiling.
If the message suggests immediate danger or a crisis, drop the roast and suggest contacting
a trusted person or the appropriate emergency support.
"""

class ComplaintBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        super().__init__(command_prefix="!", intents=intents)
        self.session = None
        self.cooldowns = {}

    async def setup_hook(self):
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90))
        if GUILD_ID:
            guild = discord.Object(id=GUILD_ID)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            log.info("Synced commands to test guild %s", GUILD_ID)
        else:
            await self.tree.sync()
            log.info("Synced global slash commands")

    async def close(self):
        if self.session and not self.session.closed:
            await self.session.close()
        await super().close()

bot = ComplaintBot()

async def generate_roast(complaint: str) -> str:
    url = f"{OLLAMA_URL}/api/chat"
    payload = {
        "model": OLLAMA_MODEL,
        "stream": False,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Roast this complaint:\n{complaint}"},
        ],
        "options": {"temperature": 0.9, "num_predict": 140},
    }
    async with bot.session.post(url, json=payload) as response:
        body = await response.json(content_type=None)
        if response.status >= 400:
            raise RuntimeError(f"Ollama returned HTTP {response.status}: {body}")
        return body.get("message", {}).get("content", "").strip()

@bot.tree.command(name="complaint", description="Submit a complaint for a savage roast.")
@app_commands.describe(text="The complaint you want ComplaintBot to roast")
async def complaint(interaction: discord.Interaction, text: str):
    if COMPLAINT_CHANNEL_ID and interaction.channel_id != COMPLAINT_CHANNEL_ID:
        await interaction.response.send_message(
            f"Use me in <#{COMPLAINT_CHANNEL_ID}>. Even complaints need proper filing.", ephemeral=True
        )
        return

    now = asyncio.get_running_loop().time()
    previous = bot.cooldowns.get(interaction.user.id, 0)
    wait = COOLDOWN_SECONDS - (now - previous)
    if wait > 0:
        await interaction.response.send_message(
            f"Give the complaint department {int(wait) + 1} seconds to recover.", ephemeral=True
        )
        return

    text = text.strip()[:MAX_INPUT_CHARS]
    if not text:
        await interaction.response.send_message("You submitted absolutely nothing. Bold complaint.", ephemeral=True)
        return

    bot.cooldowns[interaction.user.id] = now
    await interaction.response.defer(thinking=True)
    try:
        roast = await generate_roast(text)
        if not roast:
            roast = "Even the complaint has left me speechless. That's quite an achievement."
        await interaction.followup.send(roast[:MAX_OUTPUT_CHARS])
    except Exception:
        log.exception("Failed to generate roast")
        await interaction.followup.send(
            "My roast department can't reach the AI right now. Even the network is filing a complaint."
        )

@bot.tree.command(name="botstatus", description="Check whether ComplaintBot is online.")
async def botstatus(interaction: discord.Interaction):
    await interaction.response.send_message(
        f"ComplaintBot is online. AI endpoint: `{OLLAMA_URL}` | Model: `{OLLAMA_MODEL}`",
        ephemeral=True,
    )

if __name__ == "__main__":
    if not DISCORD_TOKEN:
        raise SystemExit("Set DISCORD_TOKEN in your .env file before starting ComplaintBot.")
    bot.run(DISCORD_TOKEN)
