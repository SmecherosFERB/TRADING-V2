# Crypto Pro always-on brain: Node + Playwright's Chromium, running brain.mjs.
FROM node:22-slim
WORKDIR /brain
COPY package.json ./
RUN npm install --omit=dev \
    && npx playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/* /root/.npm
COPY brain.mjs ./
ENV TV2_URL=http://trading:8000
CMD ["node", "brain.mjs"]
