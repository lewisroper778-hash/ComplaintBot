"""Explicit, bounded media operations. Optional imports stay lazy."""
import asyncio
import base64
import io
import threading
import wave
import os
import sys
from pathlib import Path
from contextlib import asynccontextmanager

MAX_IMAGE = 4 * 1024 * 1024
MAX_PCM = 8 * 48000 * 2 * 2

class MediaError(Exception):
    pass

class MediaGate:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.completed = 0
        self.failed = 0
    @asynccontextmanager
    async def session(self):
        if self.lock.locked():
            raise MediaError("Dave is already handling a media request. Try again shortly.")
        async with self.lock:
            try:
                yield
                self.completed += 1
            except BaseException:
                self.failed += 1
                raise

class SpeakerCapture:
    def __init__(self, actor_id):
        self.actor_id = actor_id
        self.pcm = bytearray()
        self.lock = threading.Lock()
    def receive(self, user, data):
        if getattr(user, "id", None) != self.actor_id:
            return
        raw = getattr(data, "pcm", None)
        if not raw:
            return
        with self.lock:
            self.pcm.extend(raw[:max(0, MAX_PCM-len(self.pcm))])
    def wav(self):
        with self.lock:
            raw = bytes(self.pcm[:len(self.pcm)//4*4])
        if len(raw) < 48000 * 4 // 2:
            raise MediaError("I didn't catch enough speech. Try again.")
        output = io.BytesIO()
        with wave.open(output, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(48000)
            w.writeframes(raw)
        return output.getvalue()

def prepare_image(raw):
    from PIL import Image, ImageOps
    if not raw or len(raw) > MAX_IMAGE:
        raise MediaError("Use a JPEG, PNG or WebP image under 4 MiB.")
    try:
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in {"JPEG", "PNG", "WEBP"} or im.width * im.height > 16_000_000:
                raise MediaError("Unsupported image or too many pixels (16 MP limit).")
            im = ImageOps.exif_transpose(im)
            im.thumbnail((768,768))
            clean = Image.new("RGB", im.size)
            clean.paste(im.convert("RGB"))
            output = io.BytesIO()
            clean.save(output, format="JPEG", quality=80)
            return base64.b64encode(output.getvalue()).decode("ascii")
    except MediaError:
        raise
    except Exception:
        raise MediaError("I couldn't decode that image.") from None

async def subprocess_bytes(args, data, timeout, limit):
    proc = await asyncio.create_subprocess_exec(*args, stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(data), timeout)
        if proc.returncode or len(out) > limit:
            raise MediaError("The local media worker failed.")
        return out
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()

async def recognise(wav, model_path):
    if not model_path or not Path(model_path).is_dir():
        raise MediaError("No local speech model installed. Ask the server owner.")
    out = await subprocess_bytes([sys.executable, str(Path(__file__).with_name("media_worker.py")), model_path],
                                  wav, 60, 4096)
    text = out.decode("utf-8", "replace").strip()[:500]
    if not text:
        raise MediaError("I couldn't recognise any speech.")
    return text

async def british_wav(text):
    return await subprocess_bytes(["espeak-ng", "--stdout", "-v", "en-gb", "-s", "165", "--stdin"],
                                  text[:500].encode(), 12, 4*1024*1024)

def enabled(name):
    return os.getenv(name, "false").lower().strip() == "true"
