"""Register explicit, ephemeral, opt-in media commands."""
import asyncio
import io
import os
from contextlib import suppress
import discord
from media import MediaError, MAX_IMAGE, MAX_VIDEO, video_frames, SpeakerCapture, prepare_image, recognise, british_wav, enabled
from ollama_client import InferenceError
from adaptive import available_mib
from chat_policy import SYSTEM_PROMPT
from calculator import chat_calculation
from companion import utility
from brain import local_reasoning
from personality import PersonalitySettings, tone_instruction

def register(bot, ask, identity, channel_id):
    def allowed(interaction):
        return bool(interaction.guild and (not channel_id or interaction.channel_id == channel_id))
    def resource_check():
        available=available_mib()
        if available is None or available < max(512,int(os.getenv("DAVE_MEDIA_MIN_AVAILABLE_MIB","2048"))):
            raise MediaError("The NAS is low on memory; media is temporarily paused.")
    def voice_channel(interaction):
        return getattr(getattr(interaction.user, "voice", None), "channel", None)
    async def connect(interaction, cls=None):
        channel = voice_channel(interaction)
        if not channel or interaction.guild.voice_client:
            raise MediaError("Join a voice channel first; Dave must not already be connected.")
        return await channel.connect(timeout=20, reconnect=False, **({"cls": cls} if cls else {}))
    async def say(vc, text):
        wav = await british_wav(text)
        source = discord.FFmpegPCMAudio(io.BytesIO(wav), pipe=True)
        try:
            vc.play(source)
            async with asyncio.timeout(30):
                while vc.is_playing():
                    await asyncio.sleep(.2)
        finally:
            vc.stop()
            source.cleanup()
    async def error(interaction, exc):
        msg = (str(exc) if isinstance(exc, MediaError) else exc.user_message if isinstance(exc, InferenceError)
               else "That local media request failed. Check /health and the server configuration.")
        await interaction.followup.send(msg, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    @bot.tree.command(name="describe_image", description="Analyse an attached image; personal images stay local.")
    @discord.app_commands.describe(nonpersonal="True only if no faces, voices, personal/confidential data; sends to NVIDIA/OpenRouter.")
    async def describe_image(interaction: discord.Interaction, image: discord.Attachment, question: str = "Describe this image.", nonpersonal: bool = False):
        model = os.getenv("DAVE_VISION_MODEL", "").strip()
        if not (model or (bot.cloud.enabled and nonpersonal)) or not allowed(interaction):
            message = ("Cloud image analysis is enabled for eligible nonpersonal images. "
                       "Set nonpersonal=true only if there are no faces or private/confidential details. "
                       "Private images require a local vision model.") if allowed(interaction) and bot.cloud.enabled else "Image understanding is disabled or unavailable here."
            await interaction.response.send_message(message, ephemeral=True)
            return
        if image.size > MAX_IMAGE:
            await interaction.response.send_message("Image exceeds the 4 MiB limit.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            async with bot.media.session():
                raw = await asyncio.wait_for(image.read(), 15)
                encoded = await asyncio.to_thread(prepare_image, raw)
                reply = None
                if nonpersonal and bot.cloud.enabled:
                    reply = await bot.cloud.image(bot.session, encoded, question, nonpersonal=True)
                    if reply:
                        reply = "Cloud-assisted (NVIDIA/OpenRouter): " + reply
                if not reply:
                    if not model:
                        raise MediaError("Cloud vision is unavailable or this image is not eligible; no local vision model is configured.")
                    resource_check()
                    reply = await bot.ai.describe_image(bot.session, model, encoded, question)
            await interaction.followup.send(reply[:1900], ephemeral=True, allowed_mentions=discord.AllowedMentions.none())
        except Exception as exc:
            await error(interaction, exc)

    @bot.tree.command(name="describe_video", description="Describe sampled frames from an uploaded MP4 (no audio).")
    @discord.app_commands.describe(nonpersonal="True only if no faces or personal/confidential data; frames may go to NVIDIA/OpenRouter.")
    async def describe_video(interaction: discord.Interaction, video: discord.Attachment, nonpersonal: bool = False):
        model = os.getenv("DAVE_VISION_MODEL", "").strip()
        if not allowed(interaction) or not (model or (bot.cloud.enabled and nonpersonal)):
            await interaction.response.send_message(
                "Video analysis requires eligible nonpersonal content for free cloud analysis or a configured local vision model.", ephemeral=True)
            return
        if video.size > MAX_VIDEO or not video.filename.casefold().endswith(".mp4"):
            await interaction.response.send_message("Use an MP4 under 8 MiB and up to 60 seconds.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            async with bot.media.session():
                available = available_mib()
                if available is None or available < 512:
                    raise MediaError("Memory headroom is too low for video decoding.")
                raw = await asyncio.wait_for(video.read(), 15)
                frames = await asyncio.to_thread(video_frames, raw)
                reply = None
                if nonpersonal and bot.cloud.enabled:
                    reply = await bot.cloud.frames(bot.session, frames, nonpersonal=True)
                    if reply:
                        reply = "Cloud-assisted, sampled video frames only (no audio): " + reply
                if not reply:
                    if not model:
                        raise MediaError("Cloud video analysis is unavailable; no local vision model is configured.")
                    resource_check()
                    at, image = frames[len(frames)//2]
                    reply = await bot.ai.describe_image(bot.session, model, image, "Describe this single video frame.")
                    reply = f"Local analysis of one frame at {at:.1f}s only (no audio): " + reply
            await interaction.followup.send(reply[:1900], ephemeral=True, allowed_mentions=discord.AllowedMentions.none())
        except Exception as exc:
            await error(interaction, exc)

    @bot.tree.command(name="say", description="Explicitly speak your text aloud in your current voice channel.")
    async def speak(interaction: discord.Interaction, text: str):
        if not enabled("DAVE_TTS") or not allowed(interaction):
            await interaction.response.send_message("British TTS is disabled or unavailable here.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        vc = None
        try:
            async with bot.media.session():
                try:
                    vc = await connect(interaction)
                    await say(vc, text)
                finally:
                    if vc:
                        with suppress(Exception):
                            await vc.disconnect(force=True)
            await interaction.followup.send("Spoken in your voice channel.", ephemeral=True)
        except Exception as exc:
            await error(interaction, exc)

    @bot.tree.command(name="voice_listen", description="Consent to Dave listening to only you for 8 seconds, once.")
    async def listen(interaction: discord.Interaction, consent: bool, speak_reply: bool = False):
        if not consent or not enabled("DAVE_VOICE") or not allowed(interaction):
            await interaction.response.send_message("No listening started. Voice must be enabled and you must give consent.", ephemeral=True)
            return
        if speak_reply and not enabled("DAVE_TTS"):
            await interaction.response.send_message("British TTS is disabled.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        vc = None
        try:
            async with bot.media.session():
                try:
                    resource_check()
                    from discord.ext import voice_recv
                    path = os.getenv("DAVE_WHISPER_MODEL", "")
                    if not os.path.isdir(path):
                        raise MediaError("No local speech model installed.")
                    vc = await connect(interaction, voice_recv.VoiceRecvClient)
                    original = voice_channel(interaction)
                    capture = SpeakerCapture(interaction.user.id)
                    await interaction.followup.send("Listening to you only for 8 seconds now. Leave voice to cancel. No audio or transcript is saved by Dave.", ephemeral=True)
                    vc.listen(voice_recv.BasicSink(capture.receive))
                    try:
                        for _ in range(32):
                            await asyncio.sleep(.25)
                            if voice_channel(interaction) != original or not vc.is_connected():
                                raise MediaError("Listening cancelled.")
                    finally:
                        vc.stop_listening()
                    # Hold an inference slot only during the short-lived STT worker.
                    async with asyncio.timeout(20):
                        await bot.ai._slots.acquire()
                    try:
                        transcript = await recognise(capture.wav(), path)
                    finally:
                        bot.ai._slots.release()
                    if voice_channel(interaction) != original:
                        raise MediaError("Listening cancelled.")
                    settings = PersonalitySettings.from_env()
                    reply = (chat_calculation(transcript) or utility(transcript) or local_reasoning(transcript)
                             or identity.reply(transcript, {}, settings))
                    if reply is None:
                        reply = await ask([{"role":"system","content":SYSTEM_PROMPT + " " + identity.instruction()
                                            + " " + tone_instruction(transcript, {}, settings) + " Answer briefly for voice."},
                                           {"role":"user","content":transcript}], temperature=.5, num_predict=120)
                    if voice_channel(interaction) != original:
                        raise MediaError("Listening cancelled.")
                    if speak_reply:
                        await say(vc, reply)
                    await interaction.followup.send(reply[:1900], ephemeral=True, allowed_mentions=discord.AllowedMentions.none())
                finally:
                    if vc:
                        with suppress(Exception):
                            await vc.disconnect(force=True)
        except Exception as exc:
            await error(interaction, exc)
