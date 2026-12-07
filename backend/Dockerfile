FROM python:3.12.3-slim

RUN groupadd --gid 10001 bot \
    && useradd --uid 10001 --gid 10001 --create-home --home-dir /home/bot \
        --shell /usr/sbin/nologin bot

WORKDIR /app

COPY backend/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY scripts/awg-peer.sh /usr/local/bin/awg-peer.sh
RUN chmod 0755 /usr/local/bin/awg-peer.sh && chown root:root /usr/local/bin/awg-peer.sh

COPY bot/ /app/bot/
COPY backend/app/ /app/app/
COPY frontend/ /app/frontend/

USER 10001
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app

# Не EXPOSE 8000: это не публичный контракт. Порт виден только docker-сети.
# WAN-HTTPS — у Caddy :443. Локальный отладочный bind остаётся loopback в main.py.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
