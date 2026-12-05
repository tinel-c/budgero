# @bnab/cursor-openai-gateway

BNAB-only OpenAI-compatible sidecar that fronts the Cursor Agent SDK.

Budgero talks to it as a normal **OpenAI Compatible** provider. Each user’s Cursor API key is sent as `Authorization: Bearer` (passthrough). The gateway does not store a shared Cursor key.

## Public URL (production)

`https://bnab.top/cursor-openai/v1`

Caddy strips `/cursor-openai` and proxies to this service on `:3100`.

## Budgero AI settings

| Field | Value |
|-------|--------|
| Provider | OpenAI Compatible |
| Endpoint URL | `https://bnab.top/cursor-openai/v1` |
| API key | your Cursor API key |
| Text / vision model | e.g. `composer-2.5` (from Test connection) |

Enable AI, save, then use chat, auto-categorize, and receipt scan as usual.

## Endpoints

| Method | Path | Notes |
|--------|------|--------|
| GET | `/health` | Liveness |
| GET | `/v1/models` | Requires Bearer Cursor key |
| POST | `/v1/chat/completions` | Stream + non-stream; tools returned as OpenAI `tool_calls` for the browser to execute |

## Local

```bash
cd packages/cursor-openai-gateway
pnpm install
pnpm dev
# curl -H "Authorization: Bearer $CURSOR_API_KEY" http://localhost:3100/v1/models
```

## Docker

```bash
docker build -t bnab/cursor-openai-gateway:local packages/cursor-openai-gateway
```
