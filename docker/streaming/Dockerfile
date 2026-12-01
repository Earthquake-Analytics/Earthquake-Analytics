FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements-streaming.txt /tmp/requirements-streaming.txt
RUN pip install --no-cache-dir -r /tmp/requirements-streaming.txt \
    && useradd --create-home --uid 10001 app \
    && mkdir -p /state \
    && chown -R app:app /app /state

COPY streaming/ /app/streaming/

USER app
ENTRYPOINT [ "python", "-m", "streaming.producer" ]
CMD [ "--mode", "live" ]
