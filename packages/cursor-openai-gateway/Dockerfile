FROM node:22-bookworm-slim

WORKDIR /app

COPY package.json ./
RUN npm install --omit=dev

COPY tsconfig.json ./
COPY src ./src

ENV PORT=3100
ENV CURSOR_OPENAI_TEMP_ROOT=/tmp/cursor-openai-gateway
EXPOSE 3100

CMD ["npm", "start"]
