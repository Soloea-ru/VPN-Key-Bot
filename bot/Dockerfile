FROM python:3.12.3-slim

RUN groupadd --gid 10001 bot \
    && useradd --uid 10001 --gid 10001 --create-home --home-dir /home/bot \
        --shell /usr/sbin/nologin bot

WORKDIR /app

COPY bot/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY scripts/awg-peer.sh /usr/local/bin/awg-peer.sh
RUN chmod 0755 /usr/local/bin/awg-peer.sh && chown root:root /usr/local/bin/awg-peer.sh

COPY bot/ /app/bot/

USER 10001
ENV PYTHONUNBUFFERED=1

CMD ["python", "-m", "bot.main"]
