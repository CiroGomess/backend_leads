FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends chromium \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --create-home --uid 10001 gmskit

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY ai_agent.py auth.py campaign_worker.py database.py evolution.py users.py ./
COPY engine/ engine/
COPY scripts/ scripts/
RUN mkdir -p .engine/data && chown -R gmskit:gmskit /app

USER gmskit
ENV CHROME=/usr/bin/chromium \
    PYTHONUNBUFFERED=1 \
    IS_PRODUCTION=true \
    SCRAPER_WEB_MODE=1 \
    SCRAPER_HOST=0.0.0.0 \
    PORT=8081

EXPOSE 8081

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8081\")}/healthz', timeout=3)"

CMD ["python", "engine/serve.py", "--host", "0.0.0.0"]
