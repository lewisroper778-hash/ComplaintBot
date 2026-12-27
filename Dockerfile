FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt requirements-voice.txt ./
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg espeak-ng libopus0 poppler-utils tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir -r requirements.txt -r requirements-voice.txt
COPY photo_gallery.py long_writing.py joke_library.py harry_takeover.py collaboration_brain.py bot.py semantic_memory.py artwork_match.py natural_media.py christmas.py runtime_guard.py public_web.py document_worker.py social_links.py cloud_client.py memory.py ollama_client.py calculator.py translation.py adult_chat.py chat_policy.py research.py reply_format.py personality.py companion.py entertainment.py instant_banter.py mentions.py brain.py intelligence.py media.py media_commands.py media_worker.py adaptive.py operations.py party51.py learning.py conversation.py morning.py natural_learning.py conversation_upgrade.py reasoning_tools.py ./
COPY character_assets/ ./character_assets/
CMD ["python", "bot.py"]

