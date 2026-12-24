"""Read Discord-supplied previews; never fetch arbitrary links or pass them to cloud."""
import re
from urllib.parse import urlsplit

_PLATFORMS = {
    "instagram.com": "Instagram", "www.instagram.com": "Instagram",
    "tiktok.com": "TikTok", "www.tiktok.com": "TikTok", "vm.tiktok.com": "TikTok",
    "vt.tiktok.com": "TikTok", "youtube.com": "YouTube", "www.youtube.com": "YouTube",
    "m.youtube.com": "YouTube", "youtu.be": "YouTube"
}

def _identity(url):
    try:
        p = urlsplit(url)
        if p.scheme != "https" or p.username or p.password or p.port not in (None, 443):
            return None
        platform = _PLATFORMS.get(p.hostname)
        if not platform or not p.path or p.path == "/":
            return None
        # Include YouTube watch ID; ignore tracking only for path-based sharing links.
        if platform == "YouTube" and p.path == "/watch":
            from urllib.parse import parse_qs
            ids = parse_qs(p.query).get("v", [])
            if len(ids) != 1 or not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", ids[0]):
                return None
            return platform, "/watch/" + ids[0]
        return platform, p.path.rstrip("/")
    except (ValueError, AttributeError):
        return None

def social_preview(text, embeds):
    for match in re.finditer(r"https://[^\s<>]+", text):
        identity = _identity(match.group().rstrip(".,)!?]"))
        if not identity:
            continue
        platform, _ = identity
        for embed in embeds[:5]:
            if _identity(getattr(embed, "url", None)) != identity:
                continue
            title = getattr(embed, "title", None) or ""
            description = getattr(embed, "description", None) or ""
            metadata = "\n".join(str(x)[:600] for x in (title, description) if x).strip()
            if metadata:
                return platform, metadata[:1000]
        return platform, None
    return None
