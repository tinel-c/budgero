import type { ServerResponse } from 'node:http';
import { runCompletion, runOneShot } from './agent.js';
import {
  conversationSeed,
  extractImages,
  formatMessagesAsPrompt,
  hasToolResults,
} from './messages.js';
import type { ChatCompletionsRequest } from './openai-types.js';
import {
  completionId,
  nonStreamTextCompletion,
  nonStreamToolCompletion,
  startOpenAiSse,
  streamToolCalls,
} from './openai-response.js';

export async function handleChatCompletions(options: {
  cursorApiKey: string;
  body: ChatCompletionsRequest;
  res: ServerResponse;
}): Promise<void> {
  const messages = options.body.messages ?? [];
  if (!messages.length) {
    throw Object.assign(new Error('messages is required'), { status: 400 });
  }

  const model = options.body.model || 'composer-2.5';
  const prompt = formatMessagesAsPrompt(messages);
  const images = extractImages(messages);
  const tools = options.body.tools;
  const stream = Boolean(options.body.stream);
  const useSession = Boolean(tools?.length) || hasToolResults(messages);
  const seed = conversationSeed(messages);

  const result = useSession
    ? await runCompletion({
        cursorApiKey: options.cursorApiKey,
        model,
        prompt,
        tools,
        images,
        sessionSeed: seed,
      })
    : await runOneShot({
        cursorApiKey: options.cursorApiKey,
        model,
        prompt,
        images,
      });

  if (result.toolCalls.length > 0) {
    if (stream) {
      streamToolCalls(options.res, model, result.toolCalls);
      return;
    }
    sendJsonCompletion(
      options.res,
      nonStreamToolCompletion({
        id: completionId(),
        model,
        toolCalls: result.toolCalls,
        content: result.text || undefined,
      })
    );
    return;
  }

  if (stream) {
    const sse = startOpenAiSse(options.res);
    sse.writeDelta({ role: 'assistant' });
    if (result.text) sse.writeDelta({ content: result.text });
    sse.writeDelta({}, 'stop');
    sse.end();
    return;
  }

  sendJsonCompletion(
    options.res,
    nonStreamTextCompletion({
      id: completionId(),
      model,
      content: result.text,
      usage: result.usage,
    })
  );
}

function sendJsonCompletion(res: ServerResponse, body: unknown): void {
  const payload = JSON.stringify(body);
  res.writeHead(200, {
    'Content-Type': 'application/json; charset=utf-8',
    'Cache-Control': 'no-store',
    'Access-Control-Allow-Origin': '*',
  });
  res.end(payload);
}
