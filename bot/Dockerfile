FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TZ=Europe/Minsk
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY dogma_bot ./dogma_bot
COPY config.json ./
RUN python -m dogma_bot.main --check
ENV DB_PATH=/app/state/dogma.db HTTP_HOST=0.0.0.0 HTTP_PORT=8830
RUN useradd -m bot && mkdir -p /app/state && chown bot /app/state
USER bot
EXPOSE 8830
CMD ["python", "-m", "dogma_bot.main"]
