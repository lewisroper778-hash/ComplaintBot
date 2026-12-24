"""Bounded, public HTTPS text fetches. No cookies, credentials, scripts or redirects."""
import asyncio
import ipaddress
import re
import socket
from html.parser import HTMLParser
from urllib.parse import urlsplit
import aiohttp
from aiohttp.abc import AbstractResolver

MAX_PAGE = 384 * 1024

class WebError(ValueError):
    pass

def validate_url(url):
    if not isinstance(url, str) or len(url) > 500 or any(ord(c) < 33 for c in url):
        raise WebError("Use a public HTTPS URL without credentials or tracking parameters.")
    try:
        p = urlsplit(url)
        host = p.hostname
        if (p.scheme != "https" or not host or p.username or p.password or p.port not in (None,443)
                or p.query or p.fragment or not re.fullmatch(r"[a-zA-Z0-9.-]+", host)
                or "." not in host or host.endswith(".")
                or re.search(r"(?:^|/)(?:login|admin|private|account|token|password|download)(?:/|$)", p.path, re.I)):
            raise WebError("Use a public HTTPS article URL without credentials, query parameters or fragments.")
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            raise WebError("Direct IP addresses are not supported.")
        if host.endswith((".local", ".localhost", ".internal", ".lan", ".home", ".test")):
            raise WebError("Private network addresses are not supported.")
        return host
    except ValueError as exc:
        if isinstance(exc, WebError):
            raise
        raise WebError("Invalid HTTPS URL.") from None

def public_ip(address):
    try:
        ip = ipaddress.ip_address(address)
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        return ip.is_global and not ip.is_multicast and not ip.is_reserved and not ip.is_loopback
    except ValueError:
        return False

class PinnedResolver(AbstractResolver):
    def __init__(self, host, entries):
        self.host, self.entries = host, entries
    async def resolve(self, host, port=0, family=socket.AF_UNSPEC):
        if host != self.host or port != 443:
            raise OSError("Unapproved destination")
        return [{"hostname":host, "host":address, "port":port, "family":af,
                 "proto":0, "flags":socket.AI_NUMERICHOST}
                for af, address in self.entries if family in (socket.AF_UNSPEC, af)]
    async def close(self):
        pass

class VisibleText(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "form", "nav", "footer", "header", "iframe", "template"}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocked = []
        self.parts = []
        self.count = 0
    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.blocked.append(tag)
    def handle_endtag(self, tag):
        if self.blocked and tag == self.blocked[-1]:
            self.blocked.pop()
    def handle_data(self, text):
        if self.blocked or self.count >= 8000:
            return
        line = " ".join(text.split())
        if line:
            line = line[:8000-self.count]
            self.parts.append(line)
            self.count += len(line)+1

def extract_text(raw, content_type):
    text = raw.decode("utf-8", "replace")
    if content_type == "text/plain":
        return " ".join(text.split())[:8000]
    parser = VisibleText()
    parser.feed(text)
    return "\n".join(parser.parts)[:8000]

async def fetch_public_text(url):
    host = validate_url(url)
    try:
        async with asyncio.timeout(12):
            records = await asyncio.get_running_loop().getaddrinfo(host,443, type=socket.SOCK_STREAM)
            entries = list(dict.fromkeys((rec[0], rec[4][0]) for rec in records))
            if not entries or len(entries) > 20 or not all(public_ip(address) for _,address in entries):
                raise WebError("The destination is not an approved public address.")
            resolver = PinnedResolver(host, entries)
            connector = aiohttp.TCPConnector(resolver=resolver, use_dns_cache=False, limit=1)
            async with aiohttp.ClientSession(connector=connector, trust_env=False,
                    cookie_jar=aiohttp.DummyCookieJar(), auto_decompress=False, timeout=aiohttp.ClientTimeout(total=10),
                    headers={"User-Agent":"DodgyDave/5.4 public webpage reader",
                             "Accept":"text/html, text/plain", "Accept-Encoding":"identity"}) as session:
                async with session.get(url, allow_redirects=False) as response:
                    if response.status != 200:
                        raise WebError("Page not accessible directly (redirects, login walls and denied access are not bypassed).")
                    if response.headers.get("Content-Encoding","identity").lower() != "identity":
                        raise WebError("Compressed public response was rejected to protect memory.")
                    kind = response.content_type
                    if kind not in {"text/html", "text/plain"}:
                        raise WebError("Only public HTML or plain text pages are supported.")
                    data=bytearray()
                    async for chunk in response.content.iter_chunked(8192):
                        data.extend(chunk)
                        if len(data) > MAX_PAGE:
                            # Bounded excerpt; never claim a complete page.
                            del data[MAX_PAGE:]
                            break
                    text = extract_text(data, kind)
                    if len(text) < 50:
                        raise WebError("No readable public text was found.")
                    return text
    except WebError:
        raise
    except (OSError, aiohttp.ClientError, TimeoutError, ValueError):
        raise WebError("The public page could not be read within the network limits.") from None
