FROM node:20-alpine

WORKDIR /app

# Install dependencies OS yang dibutuhkan Baileys (canvas/sharp tidak dipakai,
# tapi libvips/ffmpeg kadang diperlukan untuk media processing — skip untuk
# gateway text-only ini, cukup python3 untuk node-gyp kalau ada native module)
RUN apk add --no-cache \
    python3 \
    make \
    g++ \
    git

# Copy package.json duluan supaya layer npm install ter-cache
COPY package.json .

RUN npm install --omit=dev

# Copy source code
COPY index.js .

# Volume untuk menyimpan auth session WA (biar tidak hilang kalau container restart)
VOLUME ["/app/auth_info"]

ENV PORT=3002 \
    AUTH_DIR=/app/auth_info \
    LOG_LEVEL=silent \
    NODE_ENV=production

EXPOSE 3002

CMD ["node", "index.js"]
