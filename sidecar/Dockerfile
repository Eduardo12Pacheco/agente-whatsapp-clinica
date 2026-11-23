# Optional WhatsApp sidecar for clinic-wa (D21/D30).
# The simulator is the default channel; this image is built locally by the
# Compose bundle only when the `whatsapp` profile is enabled.
FROM node:24-bookworm-slim

ENV PUPPETEER_SKIP_DOWNLOAD=1 \
    NODE_ENV=production \
    SIDECAR_HOST=0.0.0.0 \
    SIDECAR_PORT=21010 \
    PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium \
    SIDECAR_DATA_DIR=/data

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        chromium \
        fontconfig \
        fonts-liberation \
        libasound2 \
        libatk-bridge2.0-0 \
        libatk1.0-0 \
        libcups2 \
        libdrm2 \
        libgbm1 \
        libnss3 \
        libxcomposite1 \
        libxdamage1 \
        libxkbcommon0 \
        libxrandr2 \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci --omit=dev \
    && npm cache clean --force

COPY src ./src

RUN mkdir -p /data && chown -R node:node /app /data
USER node

EXPOSE 21010
VOLUME ["/data"]

CMD ["node", "src/main.js"]
