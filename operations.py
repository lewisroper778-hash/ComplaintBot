"""Local administration, consistent SQLite backups and read-only Minecraft status."""
import asyncio
import hmac
import json
import os
import sqlite3
import struct
import time
from pathlib import Path
from contextlib import closing
from aiohttp import web
from adaptive import available_mib

DAVE_VERSION = "5.5.0"

def backup_database(path, retain=3):
    path=Path(path)
    if not path.is_file():
        raise RuntimeError("Memory database is missing; no empty backup created")
    directory=path.parent/"backups"
    directory.mkdir(mode=0o700,exist_ok=True)
    target=directory/f"dave-{time.time_ns()}.sqlite"
    fd=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    os.close(fd)
    try:
        with closing(sqlite3.connect(path,timeout=5)) as source, closing(sqlite3.connect(target)) as dest:
            source.backup(dest,pages=128,sleep=.05)
            if dest.execute("PRAGMA quick_check").fetchone()[0]!="ok":
                raise RuntimeError("Backup failed integrity check")
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    for old in sorted(directory.glob("dave-*.sqlite"),reverse=True)[max(1,min(7,retain)):]:
        old.unlink(missing_ok=True)
    return target.name

class AdminDashboard:
    """Read-only authenticated loopback dashboard; never expose messages or credentials."""
    def __init__(self, bot, token, port=8099):
        if len(token)<32:
            raise ValueError("Dashboard token must be at least 32 characters")
        self.bot=bot
        self.token=token
        self.port=port
        self.runner=None

    def authorised(self, request):
        # Browser Basic Auth username is dave; password is the configured token.
        import base64
        auth=request.headers.get("Authorization","")
        try:
            value=base64.b64decode(auth[6:],validate=True).decode() if auth.startswith("Basic ") else ""
        except (ValueError, UnicodeError):
            value=""
        return hmac.compare_digest(value.encode(),("dave:"+self.token).encode())

    def snapshot(self):
        b=self.bot; ai=b.ai
        snapshot = {"version":DAVE_VERSION,"uptime_seconds":int(time.monotonic()-b.started_at),
                "available_memory_mib":available_mib(),"host_load_1m":round(os.getloadavg()[0],2) if hasattr(os,"getloadavg") else None,"chat_replies":b.chat_replies,
                "chat_errors":b.chat_errors,"deep_reviews":b.checks,
                "verified_local_answers":getattr(b,"local_reasoning_count",0),
                "queue_rejections":getattr(b,"queue_rejections",0),
                "deep_review_failures":b.check_failures,"deep_deferred":b.deep_deferred,
                "inference_active":ai._admitted if ai else 0,
                "generation_tokens_per_second":round(ai.last_rate,2) if ai else 0,
                "last_prompt_tokens":getattr(ai,"last_prompt_tokens",0),
                "last_output_tokens":getattr(ai,"last_output_tokens",0),
                "last_inference_latency_seconds":round(getattr(ai,"last_latency",0),2),
                "media_busy":b.media.lock.locked(),"last_backup":b.last_backup,
                "memory_default":getattr(b.memory,"auto_enroll",b.memory.automatic),
                "text_model":ai.model if ai else "not connected",
                "voice_enabled":os.getenv("DAVE_VOICE","false")=="true",
                "tts_enabled":os.getenv("DAVE_TTS","false")=="true",
                "vision_enabled":bool(os.getenv("DAVE_VISION_MODEL")),
                "minecraft_configured":bool(os.getenv("DAVE_MINECRAFT_HOST"))}
        monitor = getattr(b, "monitor", None)
        cloud = getattr(b, "cloud", None)
        if monitor is not None:
            snapshot.update(monitor.snapshot())
        if cloud is not None:
            snapshot["cloud"] = cloud.diagnostics()
        return snapshot

    async def handle(self,request):
        if not self.authorised(request):
            raise web.HTTPUnauthorized(headers={"WWW-Authenticate":'Basic realm="Dave administration"'})
        headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff",
                 "Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"}
        data=self.snapshot()
        cloud = getattr(self.bot, "cloud", None)
        if cloud is not None:
            data["cloud_quota_remaining"] = await asyncio.to_thread(cloud.quota_remaining)
        if request.path=="/health":
            return web.json_response(data,headers=headers)
        import html
        rows="".join(f"<dt>{html.escape(k.replace('_',' ').title())}</dt><dd>{html.escape(str(v))}</dd>" for k,v in data.items())
        body='<!doctype html><html lang="en"><title>Dodgy Dave</title><meta name="viewport" content="width=device-width,initial-scale=1"><style>body{font:16px system-ui;background:#101820;color:#f3f5f7;max-width:720px;margin:40px auto;padding:20px}dl{display:grid;grid-template-columns:1fr 1fr;gap:16px;background:#1d2a35;padding:20px;border-radius:12px}dd{margin:0;text-align:right;color:#8fdbbe}p{color:#b0bcc5}</style><h1>Dodgy Dave Control Centre</h1><p>Read-only local diagnostics. Reload to refresh.</p><dl>'+rows+'</dl></html>'
        return web.Response(text=body,content_type="text/html",headers=headers)

    async def start(self):
        app=web.Application(client_max_size=1024)
        app.router.add_get("/",self.handle)
        app.router.add_get("/health",self.handle)
        self.runner=web.AppRunner(app,access_log=None)
        await self.runner.setup()
        await web.TCPSite(self.runner,"127.0.0.1",self.port).start()

    async def close(self):
        if self.runner:
            await self.runner.cleanup()

def varint(value):
    out=bytearray()
    while value>127:
        out.append((value&127)|128);value>>=7
    out.append(value)
    return bytes(out)

async def read_varint(reader):
    value=0
    for i in range(5):
        byte=(await reader.readexactly(1))[0]
        value|=(byte&127)<<(7*i)
        if not byte&128:return value
    raise ValueError("Invalid Minecraft packet")

async def minecraft_status(host,port=25565):
    """Only configured Java server; no commands/RCON, no player names retained."""
    if not host or len(host)>253 or not 1<=port<=65535:
        raise ValueError("Configure Minecraft server host and port")
    writer=None
    try:
        async with asyncio.timeout(4):
            reader,writer=await asyncio.open_connection(host,port)
            name=host.encode()
            handshake=b"\x00"+varint(767)+varint(len(name))+name+struct.pack(">H",port)+b"\x01"
            writer.write(varint(len(handshake))+handshake+b"\x01\x00")
            await writer.drain()
            length=await read_varint(reader)
            if not 2<=length<=65536:
                raise ValueError("Invalid Minecraft status length")
            packet=await reader.readexactly(length)
            # Parse from isolated packet, never beyond declared length.
            nested=asyncio.StreamReader()
            nested.feed_data(packet);nested.feed_eof()
            if await read_varint(nested)!=0: raise ValueError("Invalid status packet")
            size=await read_varint(nested)
            if not 1<=size<=length: raise ValueError("Invalid status JSON size")
            response=json.loads(await nested.readexactly(size))
            online=int(response["players"]["online"]);maximum=int(response["players"]["max"])
            if not 0<=online<=100000 or not 0<=maximum<=100000:raise ValueError("Invalid player counts")
            return online,maximum
    finally:
        if writer:
            writer.close()
            try:await writer.wait_closed()
            except OSError:pass


