/** API client for the FDE Support Co-pilot backend. */

const BASE_URL = "/api";

export async function sendChat(message, threadId, onToken, onEvent) {
  const res = await fetch(`${BASE_URL}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, thread_id: threadId }),
  });

  if (!res.ok) {
    throw new Error(`Chat error: ${res.status}`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const lines = buffer.split("\n\n");
    buffer = lines.pop() || "";

    for (const line of lines) {
      if (!line.trim()) continue;
      const eventLine = line.split("\n").find((l) => l.startsWith("event: "));
      const dataLine = line.split("\n").find((l) => l.startsWith("data: "));
      if (!eventLine || !dataLine) continue;

      const event = eventLine.replace("event: ", "").trim();
      const data = JSON.parse(dataLine.replace("data: ", "").trim());

      if (event === "token") {
        onToken(data.text);
      } else if (event === "hitl_required") {
        onEvent({ type: "hitl_required", ...data });
      } else if (event === "complete") {
        onEvent({ type: "complete", ...data });
      }
    }
  }
}

export async function approveRefund(threadId, approved) {
  const res = await fetch(`${BASE_URL}/chat/approve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ thread_id: threadId, approved }),
  });
  if (!res.ok) throw new Error(`Approve error: ${res.status}`);
  return res.json();
}

export async function sendFeedback(threadId, score, comment) {
  await fetch(`${BASE_URL}/feedback`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ thread_id: threadId, score, comment }),
  });
}
