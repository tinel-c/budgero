import assert from 'node:assert/strict';
import type { IncomingMessage } from 'node:http';
import { describe, it } from 'node:test';
import { AuthError, redactSecrets, requireCursorApiKey } from './auth.js';

function fakeReq(authorization?: string): IncomingMessage {
  return {
    headers: authorization ? { authorization } : {},
  } as IncomingMessage;
}

describe('auth', () => {
  it('requires a bearer token', () => {
    assert.throws(() => requireCursorApiKey(fakeReq()), (err: unknown) => err instanceof AuthError);
  });

  it('rejects empty or placeholder keys', () => {
    assert.throws(() => requireCursorApiKey(fakeReq('Bearer ollama')), AuthError);
    assert.throws(() => requireCursorApiKey(fakeReq('Bearer short')), AuthError);
  });

  it('accepts a Cursor API key', () => {
    const key = requireCursorApiKey(fakeReq('Bearer cursor_test_key_123456'));
    assert.equal(key, 'cursor_test_key_123456');
  });

  it('redacts secrets', () => {
    assert.equal(redactSecrets('key=cursor_test_key_123456', ['cursor_test_key_123456']), 'key=[REDACTED]');
  });
});
