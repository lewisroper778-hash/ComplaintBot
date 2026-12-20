FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bot.py memory.py ollama_client.py calculator.py chat_policy.py research.py reply_format.py personality.py companion.py entertainment.py instant_banter.py mentions.py brain.py ./
CMD ["python", "bot.py"]
