import type { OpenAIContentPart, OpenAIMessage } from './openai-types.js';

export type ParsedImage = { data: string; mimeType: string };

function partText(parts: OpenAIContentPart[]): string {
  return parts
    .filter((p): p is { type: 'text'; text: string } => p.type === 'text')
    .map((p) => p.text)
    .join('\n');
}

function partImages(parts: OpenAIContentPart[]): ParsedImage[] {
  const images: ParsedImage[] = [];
  for (const part of parts) {
    if (part.type !== 'image_url') continue;
    const url = part.image_url?.url;
    if (!url) continue;
    const match = /^data:([^;]+);base64,(.+)$/s.exec(url);
    if (match) {
      images.push({ mimeType: match[1], data: match[2] });
    }
  }
  return images;
}

export function extractTextContent(content: OpenAIMessage['content']): string {
  if (typeof content === 'string') return content;
  if (Array.isArray(content)) return partText(content);
  return '';
}

export function extractImages(messages: OpenAIMessage[]): ParsedImage[] {
  const images: ParsedImage[] = [];
  for (const message of messages) {
    if (!Array.isArray(message.content)) continue;
    images.push(...partImages(message.content));
  }
  return images;
}

/** Seed for session continuity: system prompt + first non-tool user text. */
export function conversationSeed(messages: OpenAIMessage[]): string {
  const system = messages.find((m) => m.role === 'system' || m.role === 'developer');
  const firstUser = messages.find((m) => m.role === 'user');
  return `${extractTextContent(system?.content).slice(0, 500)}|${extractTextContent(firstUser?.content).slice(0, 200)}`;
}

export function hasToolResults(messages: OpenAIMessage[]): boolean {
  return messages.some((m) => m.role === 'tool');
}

export function formatMessagesAsPrompt(messages: OpenAIMessage[]): string {
  const lines: string[] = [];
  for (const message of messages) {
    const text = extractTextContent(message.content);
    if (message.role === 'system' || message.role === 'developer') {
      lines.push(`SYSTEM:\n${text}`);
      continue;
    }
    if (message.role === 'user') {
      lines.push(`USER:\n${text}`);
      continue;
    }
    if (message.role === 'assistant') {
      if (message.tool_calls?.length) {
        const calls = message.tool_calls
          .map((c) => `${c.function.name}(${c.function.arguments}) [id=${c.id}]`)
          .join('\n');
        lines.push(`ASSISTANT tool_calls:\n${calls}${text ? `\n${text}` : ''}`);
      } else if (text) {
        lines.push(`ASSISTANT:\n${text}`);
      }
      continue;
    }
    if (message.role === 'tool') {
      lines.push(`TOOL_RESULT id=${message.tool_call_id ?? 'unknown'}:\n${text}`);
    }
  }
  lines.push(
    'Respond as the assistant. If you need a tool, call it. Do not invent tool results.'
  );
  return lines.join('\n\n');
}
