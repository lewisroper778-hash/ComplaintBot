"""Approved fictional artwork recognition, not identity inference from faces."""
import io
import os
import random
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from PIL import Image, ImageDraw
from artwork_match import (APPROVED, RESPONSE, UNKNOWN, identity_question,
                           matches_artwork, signature)
from brain import DaveIdentity
from media import MediaGate
from media_commands import register
from natural_media import PendingMedia, run_natural


def encoded(im, fmt="PNG"):
    b = io.BytesIO()
    im.save(b, fmt, quality=76)
    return b.getvalue()


def art(seed=1):
    """Synthetic full-composition test, not a person's photograph."""
    rng = random.Random(seed)
    im = Image.new("RGB", (450, 300))
    draw = ImageDraw.Draw(im)
    for x in range(0, 450, 45):
        for y in range(0, 300, 30):
            draw.rectangle((x, y, x+44, y+29), fill=tuple(rng.randrange(256) for _ in range(3)))
    return im


class ArtworkTests(unittest.TestCase):
    def test_whole_image_resize_screenshot_and_negative(self):
        original = art()
        raw = encoded(original)
        ref = signature(raw)
        self.assertIsNotNone(ref)
        self.assertTrue(matches_artwork(raw, (ref,)))
        reduced = original.resize((280, 187))
        self.assertTrue(matches_artwork(encoded(reduced, "JPEG"), (ref,)))
        screenshot = Image.new("RGB", (900, 650), (35, 37, 40))
        screenshot.paste(reduced, (263, 117))
        self.assertTrue(matches_artwork(encoded(screenshot, "JPEG"), (ref,)))
        self.assertFalse(matches_artwork(encoded(art(2)), (ref,)))
        self.assertFalse(matches_artwork(encoded(Image.new("RGB", (900, 650), "gray")), (ref,)))
        self.assertFalse(matches_artwork(b"not an image", (ref,)))
        self.assertFalse(matches_artwork(b"x" * (4*1024*1024+1), (ref,)))
        self.assertEqual(len(APPROVED), 5)

    def test_caption(self):
        for text in ("Dave, is this you?", "Is this him?", "Is that Dave?",
                     "Is this a photo of you?", "This you mush?"):
            self.assertTrue(identity_question(text), text)
        for text in ("Read the text", "Is this your favourite aircraft?", "Is this my husband?",
                     "Is this you? Also calculate 2+2"):
            self.assertFalse(identity_question(text), text)


class ArtworkDiscordTests(unittest.IsolatedAsyncioTestCase):
    async def test_local_routes_and_no_false_claim(self):
        class Tree:
            def command(self, **kwargs):
                return lambda func: SimpleNamespace(callback=func)

        raw = encoded(art())
        ref = signature(raw)
        different = encoded(art(2))
        b = SimpleNamespace(tree=Tree(), cloud=SimpleNamespace(enabled=True,image=AsyncMock()),
                            ai=SimpleNamespace(describe_image=AsyncMock(), settings=SimpleNamespace(context=4096)),
                            media=MediaGate(), session=object(), pending_media=PendingMedia())
        ask = AsyncMock(return_value="Read the screenshot.")
        b.media_handlers = register(b, ask, DaveIdentity(), 11)
        def attachment(data, filename="Dave_Profile.png"):
            return SimpleNamespace(filename=filename, size=len(data), read=AsyncMock(return_value=data))
        def message(attachments):
            return SimpleNamespace(guild=object(), channel=SimpleNamespace(id=11),
                author=SimpleNamespace(id=22), attachments=attachments)

        with patch("artwork_match.APPROVED", (ref,)), patch("artwork_match._configured_refs", return_value=()), \
             patch("media_commands.available_mib", return_value=8192), \
             patch.dict(os.environ, {"DAVE_VISION_MODEL": "local-vision", "DAVE_IMAGE_OCR": "true"}), \
             patch("media_commands.image_text", AsyncMock(return_value="Readable screenshot question")) as ocr:
            # Same approved image even under an arbitrary filename.
            result = await run_natural(b, message([attachment(raw, "random.png")]), "Dave, is this him?", (11,22))
            self.assertEqual(result, (RESPONSE, False))
            result = await run_natural(b, message([attachment(raw)]), "Please look at this attachment.", (11,22))
            self.assertEqual(result, (RESPONSE, False))
            # Matching filenames alone are never accepted; no inference on identity questions.
            result = await run_natural(b, message([attachment(different)]), "Is this you?", (11,22))
            self.assertEqual(result, (UNKNOWN, False))
            # Two images; recognise the approved one without OCR or cloud.
            result = await run_natural(b, message([attachment(different), attachment(raw)]), "Is this you?", (11,22))
            self.assertEqual(result, (RESPONSE, False))
            ocr.assert_not_awaited()
            b.ai.describe_image.assert_not_awaited()
            b.cloud.image.assert_not_awaited()
            ask.assert_not_awaited()
            # Explicit OCR/reading task remains available for a known image.
            with patch.dict(os.environ, {"DAVE_VISION_MODEL": ""}):
                result = await run_natural(b, message([attachment(raw)]), "Read the text", (11,22))
                self.assertIn("Read the screenshot", result[0])
                ocr.assert_awaited_once()
        with patch("artwork_match.APPROVED", (ref,)), patch("artwork_match._configured_refs", return_value=()), \
             patch("media_commands.available_mib", return_value=8192), \
             patch.dict(os.environ, {"DAVE_VISION_MODEL": "", "DAVE_IMAGE_OCR": "false"}):
            result = await run_natural(b, message([attachment(raw)]), "Is this you?", (11,22))
            self.assertEqual(result, (RESPONSE, False))
