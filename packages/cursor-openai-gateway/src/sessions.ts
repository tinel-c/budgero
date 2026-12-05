import { createHash, randomUUID } from 'node:crypto';
import { mkdir, rm } from 'node:fs/promises';
import path from 'node:path';

export type AgentSession = {
  sessionKey: string;
  agentId?: string;
  cwd: string;
  lastUsedAt: number;
};

const sessions = new Map<string, AgentSession>();

const TEMP_ROOT = () =>
  process.env.CURSOR_OPENAI_TEMP_ROOT?.trim() ||
  process.env.CURSOR_BRIDGE_TEMP_ROOT?.trim() ||
  path.join(process.cwd(), '.cursor-openai-tmp');

export function conversationKey(apiKey: string, model: string, seed: string): string {
  return createHash('sha256').update(`${apiKey}|${model}|${seed}`).digest('hex').slice(0, 32);
}

export async function getOrCreateSession(sessionKey: string): Promise<AgentSession> {
  const existing = sessions.get(sessionKey);
  if (existing) {
    existing.lastUsedAt = Date.now();
    return existing;
  }
  const cwd = path.join(TEMP_ROOT(), sessionKey, randomUUID());
  await mkdir(cwd, { recursive: true });
  const session: AgentSession = {
    sessionKey,
    cwd,
    lastUsedAt: Date.now(),
  };
  sessions.set(sessionKey, session);
  return session;
}

export async function disposeSession(sessionKey: string): Promise<void> {
  const session = sessions.get(sessionKey);
  if (!session) return;
  sessions.delete(sessionKey);
  await rm(session.cwd, { recursive: true, force: true }).catch(() => undefined);
}

export async function pruneIdleSessions(maxAgeMs = 60 * 60 * 1000): Promise<number> {
  const now = Date.now();
  let removed = 0;
  for (const [key, session] of sessions) {
    if (now - session.lastUsedAt > maxAgeMs) {
      sessions.delete(key);
      await rm(session.cwd, { recursive: true, force: true }).catch(() => undefined);
      removed += 1;
    }
  }
  return removed;
}

export function __resetSessionsForTests(): void {
  sessions.clear();
}
