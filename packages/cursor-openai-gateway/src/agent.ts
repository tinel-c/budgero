import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { Agent, Cursor, type SDKCustomTool, type SDKJsonValue } from '@cursor/sdk';
import { DISALLOWED_CODING_TOOLS } from './disallowed-tools.js';
import type { ParsedImage } from './messages.js';
import type { CollectedToolCall, OpenAIToolDef } from './openai-types.js';
import { conversationKey, getOrCreateSession, type AgentSession } from './sessions.js';

const DEFAULT_MODEL = 'composer-2.5';

export function resolveModel(model?: string): string {
  const trimmed = model?.trim();
  if (!trimmed || trimmed === 'test') return DEFAULT_MODEL;
  return trimmed;
}

export async function listModels(cursorApiKey: string): Promise<string[]> {
  const models = await Cursor.models.list({ apiKey: cursorApiKey });
  const ids = models.map((model) => model.id).filter(Boolean);
  return ids.length > 0 ? ids : [DEFAULT_MODEL];
}

function buildOpenAiTools(
  tools: OpenAIToolDef[] | undefined,
  collected: CollectedToolCall[]
): Record<string, SDKCustomTool> {
  const custom: Record<string, SDKCustomTool> = {};
  if (!tools?.length) return custom;

  for (const tool of tools) {
    if (tool.type !== 'function' || !tool.function?.name) continue;
    const name = tool.function.name;
    custom[name] = {
      description: tool.function.description || name,
      inputSchema: (tool.function.parameters || {
        type: 'object',
        properties: {},
      }) as Record<string, SDKJsonValue>,
      async execute(args, context) {
        const id = context.toolCallId || `call_${crypto.randomUUID().replace(/-/g, '').slice(0, 24)}`;
        collected.push({
          id,
          name,
          args: (args && typeof args === 'object' ? args : {}) as Record<string, unknown>,
        });
        // Never resolve: stop the agent from inventing results; the HTTP handler
        // returns OpenAI tool_calls from `collected` and abandons this promise.
        return new Promise<string>(() => undefined);
      },
    };
  }
  return custom;
}

async function createOrResumeAgent(options: {
  cursorApiKey: string;
  model: string;
  session: AgentSession;
  customTools: Record<string, SDKCustomTool>;
}) {
  const local = {
    cwd: options.session.cwd,
    settingSources: [] as [],
    customTools: options.customTools,
  };

  if (options.session.agentId) {
    try {
      return await Agent.resume(options.session.agentId, {
        apiKey: options.cursorApiKey,
        model: { id: options.model },
        disallowedTools: [...DISALLOWED_CODING_TOOLS],
        local,
      });
    } catch {
      options.session.agentId = undefined;
    }
  }

  const agent = await Agent.create({
    apiKey: options.cursorApiKey,
    model: { id: options.model },
    disallowedTools: [...DISALLOWED_CODING_TOOLS],
    local,
  });
  options.session.agentId = agent.agentId;
  return agent;
}

function assistantTextFromStreamEvent(event: {
  type: string;
  message?: { content?: unknown };
}): string {
  if (event.type !== 'assistant') return '';
  const content = event.message?.content;
  if (!Array.isArray(content)) return '';
  let text = '';
  for (const block of content) {
    if (block && typeof block === 'object' && 'type' in block && block.type === 'text') {
      const piece = 'text' in block && typeof block.text === 'string' ? block.text : '';
      text += piece;
    }
  }
  return text;
}

export type CompletionResult = {
  text: string;
  toolCalls: CollectedToolCall[];
  usage?: { prompt_tokens: number; completion_tokens: number; total_tokens: number };
};

export async function runCompletion(options: {
  cursorApiKey: string;
  model: string;
  prompt: string;
  tools?: OpenAIToolDef[];
  images?: ParsedImage[];
  sessionSeed: string;
  onText?: (accumulated: string) => void;
}): Promise<CompletionResult> {
  const model = resolveModel(options.model);
  const collected: CollectedToolCall[] = [];
  const customTools = buildOpenAiTools(options.tools, collected);
  const key = conversationKey(options.cursorApiKey, model, options.sessionSeed);
  const session = await getOrCreateSession(key);
  session.lastUsedAt = Date.now();

  const agent = await createOrResumeAgent({
    cursorApiKey: options.cursorApiKey,
    model,
    session,
    customTools,
  });

  const message =
    options.images && options.images.length > 0
      ? {
          text: options.prompt,
          images: options.images.map((img) => ({
            data: img.data.replace(/^data:[^;]+;base64,/, ''),
            mimeType: img.mimeType,
          })),
        }
      : options.prompt;

  const run = await agent.send(message, {
    local: { customTools },
  });

  let accumulated = '';
  let sawToolCall = false;

  for await (const event of run.stream()) {
    if (event.type === 'assistant') {
      const text = assistantTextFromStreamEvent(event);
      if (text) {
        if (text.startsWith(accumulated)) accumulated = text;
        else accumulated += text;
        options.onText?.(accumulated);
      }
    } else if (event.type === 'tool_call') {
      sawToolCall = true;
      const callId =
        ('call_id' in event && typeof event.call_id === 'string' && event.call_id) ||
        `call_${crypto.randomUUID().replace(/-/g, '').slice(0, 24)}`;
      const name = 'name' in event && typeof event.name === 'string' ? event.name : 'unknown';
      const args =
        'args' in event && event.args && typeof event.args === 'object'
          ? (event.args as Record<string, unknown>)
          : {};
      if (!collected.some((c) => c.id === callId)) {
        collected.push({ id: callId, name, args });
      }
      // Once tools are requested, stop waiting on hung execute() promises.
      if (collected.length > 0 && event.status === 'completed') {
        break;
      }
    }
  }

  if (collected.length > 0 || sawToolCall) {
    // Abandon wait(); execute() promises intentionally never resolve.
    void run.wait().catch(() => undefined);
    return { text: accumulated.trim(), toolCalls: collected };
  }

  const result = await run.wait();
  if (result.status === 'error') {
    throw new Error(result.error?.message || 'Cursor agent run failed');
  }

  const text = (result.result ?? accumulated).trim();
  const usage = result.usage
    ? {
        prompt_tokens: result.usage.inputTokens ?? 0,
        completion_tokens: result.usage.outputTokens ?? 0,
        total_tokens: (result.usage.inputTokens ?? 0) + (result.usage.outputTokens ?? 0),
      }
    : undefined;

  return { text, toolCalls: [], usage };
}

/** Stateless oneshot for categorize/receipt/connection test (no tools, no session). */
export async function runOneShot(options: {
  cursorApiKey: string;
  model: string;
  prompt: string;
  images?: ParsedImage[];
}): Promise<CompletionResult> {
  const model = resolveModel(options.model);
  const cwd = await mkdtemp(path.join(tmpdir(), 'cursor-openai-oneshot-'));
  try {
    await using agent = await Agent.create({
      apiKey: options.cursorApiKey,
      model: { id: model },
      tools: [],
      local: { cwd, settingSources: [] },
    });

    const message =
      options.images && options.images.length > 0
        ? {
            text: options.prompt,
            images: options.images.map((img) => ({
              data: img.data.replace(/^data:[^;]+;base64,/, ''),
              mimeType: img.mimeType,
            })),
          }
        : options.prompt;

    const run = await agent.send(message);
    const result = await run.wait();
    if (result.status === 'error') {
      throw new Error(result.error?.message || 'Cursor one-shot run failed');
    }
    return {
      text: (result.result ?? '').trim(),
      toolCalls: [],
      usage: result.usage
        ? {
            prompt_tokens: result.usage.inputTokens ?? 0,
            completion_tokens: result.usage.outputTokens ?? 0,
            total_tokens: (result.usage.inputTokens ?? 0) + (result.usage.outputTokens ?? 0),
          }
        : undefined,
    };
  } finally {
    await rm(cwd, { recursive: true, force: true }).catch(() => undefined);
  }
}
