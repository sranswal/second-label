FROM node:24-bookworm-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 MALLOC_ARENA_MAX=2 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt && pip check \
    && useradd --create-home --uid 10001 researcher \
    && install -d -o researcher -g researcher -m 700 /state
COPY second_label/ ./second_label/
COPY --from=web /web/dist ./frontend/dist
USER researcher
EXPOSE 8787
HEALTHCHECK --interval=15s --timeout=5s --start-period=120s --retries=3 \
    CMD python -c "import os; from urllib.request import urlopen; urlopen('http://127.0.0.1:'+os.getenv('PORT','8787')+('/healthz' if os.getenv('RAILWAY_ENVIRONMENT_ID') else '/'),timeout=4).close()"
ENTRYPOINT ["python", "-m", "second_label"]
CMD ["start", "--data-dir", "/input", "--state", "/state", "--shift-dates", "--host", "0.0.0.0"]
