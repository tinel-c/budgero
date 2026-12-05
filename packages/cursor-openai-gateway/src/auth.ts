import type { IncomingMessage } from 'node:http';
import { getHeader } from './http.js';

export class AuthError extends Error {
  status = 401;
  constructor(message: string) {
    super(message);
    this.name = 'AuthError';
  }
}

/** Budgero openai-compatible ApiKey is the Cursor API key (passthrough). */
export function requireCursorApiKey(req: IncomingMessage): string {
  const header = getHeader(req, 'authorization');
  if (!header) {
    throw new AuthError('Missing Authorization Bearer token (Cursor API key)');
  }
  const match = /^Bearer\s+(.+)$/i.exec(header.trim());
  if (!match?.[1]?.trim()) {
    throw new AuthError('Authorization must be Bearer <Cursor API key>');
  }
  const key = match[1].trim();
  // createOpenAI falls back to apiKey 'ollama' when empty — reject that noise.
  if (key === 'ollama' || key.length < 8) {
    throw new AuthError('Invalid Cursor API key');
  }
  return key;
}

export function redactSecrets(text: string, secrets: string[]): string {
  let out = text;
  for (const secret of secrets) {
    if (!secret || secret.length < 8) continue;
    out = out.split(secret).join('[REDACTED]');
  }
  return out;
}
