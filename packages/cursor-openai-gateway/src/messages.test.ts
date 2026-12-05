import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import {
  conversationSeed,
  extractImages,
  formatMessagesAsPrompt,
  hasToolResults,
} from './messages.js';
import {
  listModelsResponse,
  nonStreamTextCompletion,
  nonStreamToolCompletion,
} from './openai-response.js';

describe('messages', () => {
  it('formats OpenAI messages into a prompt', () => {
    const prompt = formatMessagesAsPrompt([
      { role: 'system', content: 'You are helpful.' },
      { role: 'user', content: 'Hello' },
      {
        role: 'assistant',
        content: null,
        tool_calls: [
          {
            id: 'call_1',
            type: 'function',
            function: { name: 'query_budget', arguments: '{}' },
          },
        ],
      },
      { role: 'tool', tool_call_id: 'call_1', content: '{"ok":true}' },
    ]);
    assert.match(prompt, /SYSTEM:/);
    assert.match(prompt, /USER:/);
    assert.match(prompt, /TOOL_RESULT id=call_1/);
    assert.equal(hasToolResults([{ role: 'tool', content: 'x', tool_call_id: '1' }]), true);
  });

  it('extracts data-url images', () => {
    const images = extractImages([
      {
        role: 'user',
        content: [
          { type: 'text', text: 'scan' },
          {
            type: 'image_url',
            image_url: { url: 'data:image/png;base64,abc123' },
          },
        ],
      },
    ]);
    assert.equal(images.length, 1);
    assert.equal(images[0].mimeType, 'image/png');
    assert.equal(images[0].data, 'abc123');
  });

  it('builds a stable conversation seed', () => {
    const seed = conversationSeed([
      { role: 'system', content: 'sys' },
      { role: 'user', content: 'hi' },
    ]);
    assert.equal(seed, 'sys|hi');
  });
});

describe('openai response shapes', () => {
  it('lists models in OpenAI format', () => {
    const body = listModelsResponse(['composer-2.5', 'auto']);
    assert.equal(body.object, 'list');
    assert.equal(body.data[0].id, 'composer-2.5');
    assert.equal(body.data[0].object, 'model');
  });

  it('shapes text and tool completions', () => {
    const text = nonStreamTextCompletion({
      id: 'chatcmpl-1',
      model: 'composer-2.5',
      content: 'hello',
    });
    assert.equal(text.choices[0].message.content, 'hello');
    assert.equal(text.choices[0].finish_reason, 'stop');

    const tools = nonStreamToolCompletion({
      id: 'chatcmpl-2',
      model: 'composer-2.5',
      toolCalls: [{ id: 'call_1', name: 'query_budget', args: { month: '2026-01' } }],
    });
    assert.equal(tools.choices[0].finish_reason, 'tool_calls');
    assert.equal(tools.choices[0].message.tool_calls?.[0].function.name, 'query_budget');
    assert.match(tools.choices[0].message.tool_calls?.[0].function.arguments ?? '', /month/);
  });
});
