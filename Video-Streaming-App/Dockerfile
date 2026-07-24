FROM node:22-slim

# git/patch are not needed to run the app itself — they're here so this same
# image can double as the RCA sandbox (agents-service/app/sandbox/
# validator.py applies candidate fixes via `git apply`, falling back to
# `patch`'s fuzzy context matching when an LLM-generated diff's line numbers
# are a little off but its content is still correct).
RUN apt-get update && apt-get install -y --no-install-recommends git patch \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci --omit=dev

COPY . .

EXPOSE 8000

CMD ["node", "index.js"]
