FROM node:22-bookworm-slim AS node-runtime

FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates ffmpeg fonts-liberation libasound2 libatk-bridge2.0-0 \
    libatk1.0-0 libcups2 libdbus-1-3 libdrm2 libgbm1 libgtk-3-0 \
    libnss3 libpango-1.0-0 libx11-xcb1 libxcomposite1 libxdamage1 \
    libxfixes3 libxkbcommon0 libxrandr2 && \
    rm -rf /var/lib/apt/lists/*

COPY --from=node-runtime /usr/local/ /usr/local/
WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci && npx remotion browser ensure

COPY pyproject.toml README.md alembic.ini ./
COPY alembic ./alembic
COPY techshorts ./techshorts
COPY video ./video
COPY ["STYLE BIBLE.txt", "Style Frame.png", "Grid Plate.png", "./"]
RUN pip install .

RUN mkdir -p /app/data /app/media /app/exports /app/video/public/generated
EXPOSE 8000
CMD ["techshorts", "serve", "--host", "0.0.0.0", "--port", "8000"]
