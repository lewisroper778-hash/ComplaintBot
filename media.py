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
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
                env={"PATH":os.environ.get("PATH","/usr/local/bin:/usr/bin:/bin"),"LANG":"C.UTF-8","HOME":"/tmp","OMP_THREAD_LIMIT":"1"})
    try:
        out, _ = await asyncio.wait_for(proc.communicate(data), timeout)
        if proc.returncode or len(out) > limit:
            raise MediaError("The local media worker failed.")
        return out
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()

def prepare_ocr_image(raw):
    """Keep screenshot text legible, remove metadata, and bound pixel count."""
    from PIL import Image, ImageOps
    if not raw or len(raw) > MAX_IMAGE:
        raise MediaError("Use a JPEG, PNG or WebP image under 4 MiB.")
    try:
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in {"JPEG", "PNG", "WEBP"} or im.width * im.height > 16_000_000:
                raise MediaError("Unsupported image or too many pixels (16 MP limit).")
            im = ImageOps.exif_transpose(im)
            im.thumbnail((2400, 2400))
            gray = ImageOps.grayscale(im)
            clean = Image.new("L", gray.size)
            clean.paste(gray)
            buf = io.BytesIO()
            clean.save(buf, format="PNG")
            return buf.getvalue()
    except MediaError:
        raise
    except Exception:
        raise MediaError("I couldn't decode that image.") from None

async def image_text(raw):
    """OCR only, using a bounded local subprocess. No model download or network."""
    png = await asyncio.to_thread(prepare_ocr_image, raw)
    try:
        out = await subprocess_bytes(
            ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "11"],
            png, 15, 24000)
    except (OSError, asyncio.TimeoutError):
        raise MediaError("Local screenshot reading is temporarily unavailable.") from None
    return out.decode("utf-8", "replace").strip()[:6500]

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

MAX_VIDEO = 8 * 1024 * 1024
MAX_VIDEO_SECONDS = 60

def video_frames(raw):
    """Decode three bounded visual samples from an uploaded MP4; no audio or network."""
    import json
    import math
    import subprocess
    import tempfile
    if not raw or len(raw) > MAX_VIDEO:
        raise MediaError("Use an MP4 video under 8 MiB and at most 60 seconds.")
    try:
        with tempfile.TemporaryDirectory(prefix="dave-video-") as folder:
            path = Path(folder) / "video.mp4"
            path.write_bytes(raw)
            info = subprocess.run(
                ["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
                 "-f", "mov", "-enable_drefs", "0", "-select_streams", "v:0", "-show_entries",
                 "stream=width,height:format=duration", "-of", "json", str(path)],
                capture_output=True, timeout=8, check=True, env={"PATH":os.environ.get("PATH","/usr/bin:/bin"),"LANG":"C.UTF-8"})
            data = json.loads(info.stdout)
            stream = data["streams"][0]
            width, height = int(stream["width"]), int(stream["height"])
            duration = float(data["format"]["duration"])
            if (not math.isfinite(duration) or not 0 < duration <= MAX_VIDEO_SECONDS
                    or not 0 < width <= 1920 or not 0 < height <= 1920
                    or width * height > 1920 * 1080):
                raise MediaError("Use a video up to 60 seconds and 1080p resolution.")
            samples = []
            for fraction in (.08, .28, .5, .72, .92):
                at = duration * fraction
                frame = subprocess.run(
                    ["ffmpeg", "-nostdin", "-v", "error", "-max_alloc", "67108864",
                     "-protocol_whitelist", "file,pipe", "-f", "mov", "-enable_drefs", "0", "-threads", "1",
                     "-ss", f"{at:.3f}", "-i", str(path), "-map", "0:v:0",
                     "-an", "-sn", "-dn", "-filter_threads", "1",
                     "-vf", "scale=640:640:force_original_aspect_ratio=decrease",
                     "-frames:v", "1", "-threads", "1", "-f", "image2pipe",
                     "-vcodec", "mjpeg", "pipe:1"],
                    capture_output=True, timeout=6, check=True, env={"PATH":os.environ.get("PATH","/usr/bin:/bin"),"LANG":"C.UTF-8"})
                if frame.stdout:
                    samples.append((at, prepare_image(frame.stdout)))
            if not samples:
                raise MediaError("No usable video frames were decoded.")
            if len(samples) <= 3:
                return samples
            # Preserve opening and closing context, select an interior scene
            # that differs most from the endpoints. Tiny grayscale signatures
            # are cheap and do not require embeddings or another model.
            from PIL import Image
            def signature(sample):
                with Image.open(io.BytesIO(base64.b64decode(sample[1]))) as image:
                    return list(image.convert("L").resize((16, 16)).getdata())
            first, last = signature(samples[0]), signature(samples[-1])
            def difference(sample):
                v = signature(sample)
                return min(sum(abs(a-b) for a,b in zip(v, first)),
                           sum(abs(a-b) for a,b in zip(v, last)))
            interior = max(samples[1:-1], key=lambda x: (difference(x), -abs(x[0]-duration/2)))
            return [samples[0], interior, samples[-1]]
    except MediaError:
        raise
    except (ValueError, KeyError, IndexError, TypeError, OSError, subprocess.SubprocessError):
        raise MediaError("I couldn't decode that MP4 within the media limits.") from None

MAX_DOCUMENT = 4 * 1024 * 1024
MAX_AUDIO = 8 * 1024 * 1024

async def document_text(raw, filename):
    """Extract local plain text or first ten PDF pages; never send to cloud."""
    if not raw or len(raw) > MAX_DOCUMENT:
        raise MediaError("Use a text or PDF file under 4 MiB.")
    if filename.casefold().endswith((".txt", ".md", ".csv", ".srt", ".vtt")):
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise MediaError("Use a UTF-8 text file.") from None
        if "\x00" in text:
            raise MediaError("Not a plain text file.")
    elif filename.casefold().endswith(".pdf"):
        output = await subprocess_bytes([sys.executable, str(Path(__file__).with_name("document_worker.py"))],
                                        raw, 15, 16000)
        text = output.decode("utf-8", "replace")
    else:
        raise MediaError("Supported files: PDF, TXT, MD, CSV, SRT and VTT.")
    text = text.strip()
    if not text:
        raise MediaError("No readable text; scanned PDFs require OCR and are not supported.")
    return text[:8000]

async def speech_wav(raw, filename):
    """Decode at most 30s of user-provided speech; local formats only."""
    formats = {".wav":"wav", ".mp3":"mp3", ".ogg":"ogg", ".flac":"flac", ".m4a":"mov", ".mp4":"mov"}
    kind = formats.get(Path(filename).suffix.casefold())
    if not kind or not raw or len(raw) > MAX_AUDIO:
        raise MediaError("Use a speech recording in WAV, MP3, OGG, FLAC or M4A under 8 MiB.")
    return await subprocess_bytes(["ffmpeg","-nostdin","-v","error","-protocol_whitelist","file,pipe",
          "-max_alloc","67108864","-threads","1","-f",kind,"-i","pipe:0","-t","30",
          "-vn","-sn","-dn","-ac","1","-ar","16000","-f","wav","pipe:1"],
          raw,15,1024*1024)
