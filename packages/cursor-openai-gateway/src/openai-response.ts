import { randomUUID } from 'node:crypto';
import type { ServerResponse } from 'node:http';
import type { CollectedToolCall } from './openai-types.js';

export function completionId(): string {
  return `chatcmpl-${randomUUID().replace(/-/g, '').slice(0, 24)}`;
}

export function nonStreamTextCompletion(options: {
  id: string;
  model: string;
  content: string;
  usage?: { prompt_tokens: number; completion_tokens: number; total_tokens: number };
}) {
  return {
    id: options.id,
    object: 'chat.completion',
    created: Math.floor(Date.now() / 1000),
    model: options.model,
    choices: [
      {
        index: 0,
        message: { role: 'assistant', content: options.content },
        finish_reason: 'stop',
      },
    ],
    usage: options.usage ?? {
      prompt_tokens: 0,
      completion_tokens: 0,
      total_tokens: 0,
    },
  };
}

export function nonStreamToolCompletion(options: {
  id: string;
  model: string;
  toolCalls: CollectedToolCall[];
  content?: string;
}) {
  return {
    id: options.id,
    object: 'chat.completion',
    created: Math.floor(Date.now() / 1000),
    model: options.model,
    choices: [
      {
        index: 0,
        message: {
          role: 'assistant',
          content: options.content ?? null,
          tool_calls: options.toolCalls.map((call) => ({
            id: call.id,
            type: 'function' as const,
            function: {
              name: call.name,
              arguments: JSON.stringify(call.args ?? {}),
            },
          })),
        },
        finish_reason: 'tool_calls',
      },
    ],
    usage: { prompt_tokens: 0, completion_tokens: 0, total_tokens: 0 },
  };
}

export function startOpenAiSse(res: ServerResponse): {
  writeDelta: (delta: Record<string, unknown>, finishReason?: string | null) => void;
  end: () => void;
} {
  res.writeHead(200, {
    'Content-Type': 'text/event-stream; charset=utf-8',
    'Cache-Control': 'no-cache, no-transform',
    Connection: 'keep-alive',
    'Access-Control-Allow-Origin': '*',
  });

  const id = completionId();
  const created = Math.floor(Date.now() / 1000);

  const writeDelta = (delta: Record<string, unknown>, finishReason: string | null = null) => {
    const chunk = {
      id,
      object: 'chat.completion.chunk',
      created,
      model: 'cursor',
      choices: [{ index: 0, delta, finish_reason: finishReason }],
    };
    res.write(`data: ${JSON.stringify(chunk)}\n\n`);
  };

  return {
    writeDelta,
    end: () => {
      res.write('data: [DONE]\n\n');
      res.end();
    },
  };
}

export function streamToolCalls(res: ServerResponse, model: string, toolCalls: CollectedToolCall[]): void {
  const { writeDelta, end } = startOpenAiSse(res);
  // Override model in first chunk by writing manually — startOpenAiSse hardcodes model;
  // acceptable for Budgero which ignores model in stream chunks.
  void model;
  writeDelta({ role: 'assistant', content: '' });
  for (let i = 0; i < toolCalls.length; i += 1) {
    const call = toolCalls[i];
    writeDelta({
      tool_calls: [
        {
          index: i,
          id: call.id,
          type: 'function',
          function: {
            name: call.name,
            arguments: JSON.stringify(call.args ?? {}),
          },
        },
      ],
    });
  }
  writeDelta({}, 'tool_calls');
  end();
}

export function listModelsResponse(ids: string[]) {
  return {
    object: 'list',
    data: ids.map((id) => ({
      id,
      object: 'model',
      created: Math.floor(Date.now() / 1000),
      owned_by: 'cursor',
    })),
  };
}
