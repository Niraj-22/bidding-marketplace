import type { ChatDone } from "./types";

export interface ChatTurn {
  role: "user" | "assistant";
  content: string;
}

/**
 * Stream a reply from the shopping assistant. The server sends `token` events as the model writes and
 * one final `done` event with the retrieved products and the item ids it verifiably cited.
 * (POST + streaming body, so EventSource cannot be used: we parse the event stream by hand.)
 */
export async function streamChat(
  messages: ChatTurn[],
  onToken: (t: string) => void,
  signal: AbortSignal,
): Promise<ChatDone> {
  const res = await fetch("/api/ai/chat", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ messages }),
    signal,
  });
  if (!res.ok || !res.body) {
    let msg = `The assistant could not be reached (${res.status}).`;
    try {
      const j = (await res.json()) as { error?: { message?: string } };
      if (j.error?.message) msg = j.error.message;
    } catch {
      /* keep the default message */
    }
    throw new Error(msg);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let done: ChatDone | null = null;
  for (;;) {
    const { value, done: finished } = await reader.read();
    if (finished) break;
    buffer += decoder.decode(value, { stream: true });
    let idx: number;
    while ((idx = buffer.indexOf("\n\n")) !== -1) {
      const block = buffer.slice(0, idx);
      buffer = buffer.slice(idx + 2);
      let event = "message";
      let data = "";
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) data += line.slice(5).trim();
      }
      if (!data) continue;
      const payload = JSON.parse(data) as { t?: string } & Partial<ChatDone>;
      if (event === "token" && payload.t) onToken(payload.t);
      if (event === "done") done = { source: payload.source ?? "ai", products: payload.products ?? [], cited: payload.cited ?? [] };
    }
  }
  return done ?? { source: "fallback", products: [], cited: [] };
}
