export type Message = {
  role: "system" | "user" | "assistant";
  content: string;
};
export type Options = {
  temperature?: number;
  max_tokens?: number;
  signal?: AbortSignal;
};
export type Completion = {
  id: string;
  model: string;
  choices: { index: number; message: Message; finish_reason: string | null }[];
  usage?: Record<string, number>;
};
export type Chunk = {
  id: string;
  model: string;
  choices: {
    index: number;
    delta: Partial<Message>;
    finish_reason: string | null;
  }[];
  usage?: Record<string, number>;
};
export class GatewayError extends Error {
  constructor(
    message: string,
    public code: string,
    public requestId?: string,
  ) {
    super(message);
    this.name = "GatewayError";
  }
}
export class Gateway {
  constructor(
    private baseUrl: string,
    private apiKey: string,
  ) {}
  private async request(path: string, payload?: object, signal?: AbortSignal) {
    const r = await fetch(this.baseUrl.replace(/\/$/, "") + "/" + path, {
      method: payload ? "POST" : "GET",
      headers: {
        Authorization: `Bearer ${this.apiKey}`,
        "Content-Type": "application/json",
      },
      body: payload ? JSON.stringify(payload) : undefined,
      signal: signal ?? AbortSignal.timeout(300000),
    });
    if (!r.ok) {
      const data = await r.json();
      throw new GatewayError(
        data.error?.message || "Request failed",
        data.error?.code || "gateway_error",
        r.headers.get("x-request-id") || undefined,
      );
    }
    return r;
  }
  async models(): Promise<{
    object: "list";
    data: { id: string; object: "model"; owned_by: string }[];
  }> {
    return (await this.request("models")).json();
  }
  async complete(
    model: string,
    messages: Message[],
    options: Options = {},
  ): Promise<Completion> {
    const { signal, ...params } = options;
    return (
      await this.request(
        "chat/completions",
        { ...params, model, messages, stream: false },
        signal,
      )
    ).json();
  }
  async *stream(
    model: string,
    messages: Message[],
    options: Options = {},
  ): AsyncGenerator<Chunk> {
    const { signal, ...params } = options;
    const response = await this.request(
      "chat/completions",
      { ...params, model, messages, stream: true },
      signal,
    );
    if (!response.body)
      throw new GatewayError("Missing response body", "stream_interrupted");
    const reader = response.body.getReader(),
      decoder = new TextDecoder();
    let buffer = "";
    try {
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let split;
        while ((split = buffer.indexOf("\n")) !== -1) {
          const line = buffer.slice(0, split).trim();
          buffer = buffer.slice(split + 1);
          if (!line.startsWith("data:")) continue;
          const text = line.slice(5).trim();
          if (text === "[DONE]") return;
          if (!text) continue;
          const chunk = JSON.parse(text);
          if (chunk.error)
            throw new GatewayError(
              chunk.error.message,
              chunk.error.code,
              chunk.error.request_id,
            );
          yield chunk as Chunk;
        }
      }
      throw new GatewayError(
        "Stream ended without completion marker",
        "stream_interrupted",
      );
    } finally {
      await reader.cancel();
      reader.releaseLock();
    }
  }
}
