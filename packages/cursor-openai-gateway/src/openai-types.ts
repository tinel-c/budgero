export type OpenAIChatRole = 'system' | 'user' | 'assistant' | 'tool' | 'developer';

export type OpenAIContentPart =
  | { type: 'text'; text: string }
  | { type: 'image_url'; image_url: { url: string; detail?: string } };

export type OpenAIMessage = {
  role: OpenAIChatRole;
  content?: string | OpenAIContentPart[] | null;
  name?: string;
  tool_calls?: OpenAIToolCall[];
  tool_call_id?: string;
};

export type OpenAIToolCall = {
  id: string;
  type: 'function';
  function: { name: string; arguments: string };
};

export type OpenAIToolDef = {
  type: 'function';
  function: {
    name: string;
    description?: string;
    parameters?: Record<string, unknown>;
  };
};

export type ChatCompletionsRequest = {
  model?: string;
  messages?: OpenAIMessage[];
  stream?: boolean;
  tools?: OpenAIToolDef[];
  max_tokens?: number;
  max_completion_tokens?: number;
  user?: string;
};

export type CollectedToolCall = {
  id: string;
  name: string;
  args: Record<string, unknown>;
};
