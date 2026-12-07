FROM python:3.12.3-slim

RUN groupadd --gid 10001 app \
    && useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin app

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/

USER 10001

# Не EXPOSE 8000: это не публичный контракт. Слушаем только loopback контейнера.
CMD ["uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"]
