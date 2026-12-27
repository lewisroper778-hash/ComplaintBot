"""Ordinary-chat access to the same bounded media operations as legacy commands."""
import re
import time
from collections import OrderedDict
from types import SimpleNamespace

from social_links import social_preview
from artwork_match import identity_question

IMAGE = {"jpg","jpeg","png","webp"}
DOCUMENT = {"pdf","txt","md","csv","srt","vtt"}
AUDIO = {"wav","mp3","ogg","flac","m4a"}
VIDEO = {"mp4"}

def clean(text):
    return re.sub(r"^(?:(?:hey|hi|oi)\s+)?(?:(?:dodgy\s+)?dave[,!: ]+)?", "", text.strip(), flags=re.I)

def nonpersonal_assertion(text):
    # Explicit content eligibility, not a provider or feature opt-in.
    value = clean(text).casefold().replace("’","'").strip(" .!?")
    if re.search(r"\b(?:not nonpersonal|not public|contains (?:a face|faces|personal|private)|with (?:faces|personal|private))\b",value):
        return False
    return bool(re.search(r"\bnon[- ]?personal (?:image|video|picture|media|content)\b|\b(?:is|it's|it is|they are) non[- ]?personal\b|\bno faces or (?:personal|private|confidential) (?:info(?:rmation)?|data|details)\b",value))

def speech_assertion(text):
    value = clean(text).casefold()
    return bool(re.search(r"\b(?:authori[sz]ed speech|i (?:have permission|am authorised|am authorized) to share (?:this |the )?(?:speech|recording))\b",value)
                and not re.search(r"\b(?:not authori[sz]ed|no permission|contains music|with music)\b",value))

def task_for_image(question):
    v = question.casefold()
    if re.search(r"\b(?:read|extract|ocr|text|writing)\b",v): return "Read the text."
    if re.search(r"\b(?:error|troubleshoot|fix|screenshot)\b",v): return "Troubleshoot this screenshot."
    if re.search(r"\b(?:objects?|identify)\b",v): return "Identify objects."
    if re.search(r"\b(?:claims?|misleading|misinformation|fact.check)\b",v): return "Check visible claims."
    return "Describe this image."

class PendingMedia:
    def __init__(self, clock=time.monotonic):
        self.clock=clock
        self.items=OrderedDict()
    def set(self,key,kind,attachment,question,private):
        self.prune()
        self.items[key]=(self.clock()+300,kind,attachment,question,private)
        self.items.move_to_end(key)
        while len(self.items)>64: self.items.popitem(last=False)
    def prune(self):
        for key,item in list(self.items.items()):
            if item[0] <= self.clock(): self.items.pop(key,None)
    def clear(self,key):
        self.items.pop(key,None)
    def confirmed(self,key,text):
        self.prune()
        item=self.items.get(key)
        if not item: return None
        _,kind,attachment,question,private=item
        appropriate = speech_assertion(text) if kind=="audio" else nonpersonal_assertion(text)
        if not appropriate:
            if clean(text).strip(" .!?").casefold() in {"no","cancel","forget it","never mind"}:
                self.clear(key)
            return None
        self.clear(key)
        return kind,attachment,question,private

class RecentVisualContext:
    """Short-lived, same-speaker text only. Never store image bytes or private results."""
    def __init__(self, clock=time.monotonic, ttl=300):
        self.clock = clock
        self.ttl = ttl
        self.items = OrderedDict()

    def prune(self):
        now = self.clock()
        for key, (expires, _, _) in list(self.items.items()):
            if expires <= now:
                self.items.pop(key, None)

    def clear(self, key):
        self.items.pop(key, None)

    def set(self, key, question, answer):
        from adaptive import safe_turn
        self.clear(key)
        self.prune()
        if not safe_turn(question) or not safe_turn(answer):
            return False
        self.items[key] = (self.clock() + self.ttl, question[:500], answer[:1900])
        while len(self.items) > 64:
            self.items.popitem(last=False)
        return True

    def get(self, key):
        self.prune()
        item = self.items.get(key)
        return item[1:] if item else None


def visual_followup(text, previous=None, reference=""):
    """Explicit image review or an immediate visual-specific follow-up, not arbitrary chat."""
    value = clean(text)
    target = re.search(r"\b(?:image|photo(?:graph)?|picture|screenshot|visual (?:analysis|identification)|aircraft identification|what you saw|what you can see)\b", value, re.I)
    follow = re.search(r"\b(?:double[- ]check|recheck|review|verify|reconsider|correct|sure|certain|confirm|earlier|previous|your (?:answer|description|identification)|that|this|it|again)\b", value, re.I)
    if target and follow:
        return True
    if not previous:
        return False
    if reference and (reference in previous[1] or previous[1] in reference):
        return True
    return bool(re.search(r"\b(?:double[- ]check|recheck|verify|are you (?:sure|certain))\b", value, re.I)
                and re.search(r"\b(?:registration|aircraft|airport|engine|livery|colour|color|model|identification|visible|text)\b", value, re.I))


class MediaReply(str):
    def __new__(cls, text, model):
        obj = super().__new__(cls, text)
        obj.model = model
        return obj


class ChatResult:
    """Transport-independent callback response; not sent to Discord until the chat handler delivers it."""
    def __init__(self,message):
        self.parts=[]
        self.message=message
        self.interaction=SimpleNamespace(guild=getattr(message,"guild",None),channel_id=message.channel.id,
            user=message.author,_dave_media_model=None,response=SimpleNamespace(send_message=self.send,defer=self.defer),
            followup=SimpleNamespace(send=self.send))
    async def send(self,text,**kwargs):
        # The real-time listening indicator must arrive before capture begins.
        if str(text).startswith("Listening to you only for 8 seconds"):
            import discord
            await self.message.reply(str(text),mention_author=False,allowed_mentions=discord.AllowedMentions.none())
        else:
            self.parts.append(str(text))
    async def defer(self,**kwargs):
        pass
    def text(self):
        text = "\n\n".join(self.parts) or "I couldn't finish that media request."
        model = self.interaction._dave_media_model
        return MediaReply(text, model) if model else text

def _ask_page(text):
    match=re.search(r"https://[^\s<>]+",text)
    if not match: return None
    url=match.group(0).rstrip(".,)!?]")
    if social_preview(url,[]): return None
    return url if re.search(r"\b(?:summari[sz]e|analys[ez]e|read|explain|what do you think|thoughts on|review)\b",text,re.I) else None

def natural_candidate(bot,message,text,key):
    return bool(getattr(message,"attachments",None) or key in bot.pending_media.items or
                _ask_page(clean(text)) or re.search(r"\b(?:transcript|captions?)\s*:|^(?:(?:hey|hi|oi)\s+)?(?:dave[,!: ]+)?(?:say (?:this|the following) aloud|speak this in voice|listen to (?:me|my voice) for)",text,re.I))

async def run_natural(bot,message,text,key):
    """Return (response, private) when a naturally requested media operation is handled."""
    import os
    question=clean(text)
    private=bool(re.search(r"\b(?:privately|dm me|in (?:a )?private message)\b",question,re.I))
    attachments=list(getattr(message,"attachments",[]) or [])
    pending=bot.pending_media.confirmed(key,text)
    handler=None; args=()
    if pending:
        kind,attachment,question,old_private=pending
        private=private or old_private
        attested=True
    elif attachments:
        bot.pending_media.clear(key)
        if len(attachments)>1:
            match_art = bot.media_handlers.get("identify_artworks")
            if match_art and len(attachments) <= 3 and all(str(getattr(a,"filename","")).rsplit(".",1)[-1].casefold() in IMAGE for a in attachments):
                result=ChatResult(message)
                await match_art(result.interaction, attachments, question)
                return result.text(),private
            return "Please send one attachment at a time so I don't mix them up.",private
        attachment=attachments[0]
        ext=str(getattr(attachment,"filename","")).rsplit(".",1)[-1].casefold()
        kind = "image" if ext in IMAGE else "video" if ext in VIDEO else "document" if ext in DOCUMENT else "audio" if ext in AUDIO else None
        if not kind: return "I can read PNG, JPEG, WebP, MP4, PDF, text, CSV, captions or authorised speech recordings.",private
        attested=speech_assertion(text) if kind=="audio" else nonpersonal_assertion(text)
        if kind == "video" and not attested and not os.getenv("DAVE_VISION_MODEL","").strip():
            if not bot.cloud.enabled:
                return "Image and video understanding are unavailable at the moment.",private
            bot.pending_media.set(key,kind,attachment,question,private)
            return ("Is this nonpersonal media with no faces or private/confidential information? If so, say “Dave, it's nonpersonal” and I'll take a look."),private
        if kind=="audio" and not attested:
            bot.pending_media.set(key,kind,attachment,question,private)
            return "If you have permission to share this speech and it contains no music, say “Dave, this is authorised speech.”",private
    else:
        m=re.match(r"^(?:(?:can|could|would) you\s+)?(?:summari[sz]e|analys[ez]e|check|read) (?:this |the |my )?(?:transcript|captions?)\s*:\s*(.+)$",question,re.I|re.S)
        if m:
            handler="analyse_transcript";args=(m[1],)
        elif url:=_ask_page(question):
            handler="summarise_page";args=(url,"Summarise the page and distinguish claims from facts.")
        elif m:=re.fullmatch(r"(?:say (?:this|the following) aloud|speak this in voice)\s*:\s*(.{1,500})",question,re.I|re.S):
            handler="say";args=(m[1],)
        elif re.fullmatch(r"(?:listen to me|listen to my voice) for (?:8|eight) seconds(?: please)?[.!?]*",question,re.I):
            # Explicit request to listen to the requesting speaker for a bounded duration.
            handler="voice_listen";args=(True,False);private=True
        else:
            return None
        kind=None
    if kind=="image":
        handler="describe_image";args=(attachment, task_for_image(question) if attested and not identity_question(question) else question[:250] or "Describe this image.",attested)
    elif kind=="video":
        handler="describe_video";args=(attachment,attested)
    elif kind=="document":
        handler="read_document";args=(attachment,question[:300] or "Summarise the key points.")
    elif kind=="audio":
        handler="transcribe_audio";args=(attachment,attested)
    method=bot.media_handlers.get(handler)
    if not method:
        return "That media feature is not available right now.",private
    result=ChatResult(message)
    await method(result.interaction,*args)
    return result.text(),private

