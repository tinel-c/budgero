import { createServer } from 'node:http';
import { listModels } from './agent.js';
import { AuthError, redactSecrets, requireCursorApiKey } from './auth.js';
import { handleChatCompletions } from './completions.js';
import { matchPath, readJsonBody, sendError, sendJson } from './http.js';
import type { ChatCompletionsRequest } from './openai-types.js';
import { listModelsResponse } from './openai-response.js';
import { pruneIdleSessions } from './sessions.js';

const PORT = Number(process.env.PORT || 3100);

const server = createServer(async (req, res) => {
  const { path } = matchPath(req.url);

  if (req.method === 'OPTIONS') {
    res.writeHead(204, {
      'Access-Control-Allow-Origin': '*',
      'Access-Control-Allow-Headers': 'Authorization, Content-Type',
      'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
    });
    res.end();
    return;
  }

  try {
    if (req.method === 'GET' && (path === '/health' || path === '/v1/health')) {
      sendJson(res, 200, { ok: true });
      return;
    }

    if (req.method === 'GET' && path === '/v1/models') {
      const apiKey = requireCursorApiKey(req);
      const ids = await listModels(apiKey);
      sendJson(res, 200, listModelsResponse(ids));
      return;
    }

    if (req.method === 'POST' && path === '/v1/chat/completions') {
      const apiKey = requireCursorApiKey(req);
      const body = await readJsonBody<ChatCompletionsRequest>(req);
      await handleChatCompletions({ cursorApiKey: apiKey, body, res });
      return;
    }

    sendJson(res, 404, { error: { message: `Not found: ${path}`, type: 'invalid_request_error' } });
  } catch (error) {
    if (res.headersSent) {
      console.error('[cursor-openai-gateway]', redactSecrets(String(error), []));
      res.end();
      return;
    }
    if (error instanceof AuthError) {
      sendJson(res, error.status, { error: { message: error.message, type: 'authentication_error' } });
      return;
    }
    sendError(res, error);
  }
});

server.listen(PORT, () => {
  console.log(`[cursor-openai-gateway] listening on :${PORT} (/v1)`);
});

setInterval(() => {
  void pruneIdleSessions();
}, 15 * 60 * 1000).unref();
