// All calls to the backend. The only secret here is the user's own login token, kept in this browser.
const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const TOKEN = "cravegenie_token";

export const hasToken = () => Boolean(localStorage.getItem(TOKEN));
export const saveToken = (token) => localStorage.setItem(TOKEN, token);
export const forgetToken = () => localStorage.removeItem(TOKEN);

// Sends a request. If it fails, throws an Error with the backend's own message.
async function send(path, method = "GET", body, signal) {
  const isSound = body instanceof ArrayBuffer;
  const headers = { "Content-Type": isSound ? "audio/wav" : "application/json" };
  if (hasToken()) headers.Authorization = `Bearer ${localStorage.getItem(TOKEN)}`;
  const response = await fetch(API + path, { method, headers, signal, body: isSound ? body : body && JSON.stringify(body) }).catch(() => {
    throw new Error("Cannot reach the server. It may be waking up. Please try again in a minute.");
  });
  if (!response.ok) {
    const answer = await response.json().catch(() => ({}));
    const error = new Error(answer.error?.message || "Please check what you entered and try again.");
    error.status = response.status;
    error.code = answer.error?.code;
    throw error;
  }
  return response;
}

export async function call(path, method, body) {
  const response = await send(path, method, body);
  return response.status === 204 ? null : response.json();
}

// Speech to text: a WAV recording becomes {text, clear}.
export const hearSound = (wav, interrupted) => call(`/api/voice/hear?interrupted=${interrupted}`, "POST", wav);

// Text to speech: returns the sound file.
// The live connection for one sentence. The token goes into the first message, never into the address.
export const openLive = () => new WebSocket(`${API.replace(/^http/, "ws")}/api/voice/live`);
export const readToken = () => localStorage.getItem(TOKEN);
export const speakText = async (text) => (await send("/api/voice/speak", "POST", { text })).arrayBuffer();

// Sends a chat message and calls onEvent for every event while the answer streams in.
// more: {chat_id, dish_id: the dish that was pressed, order_id: an order to repeat, interrupted_at: see voice.js}
export async function streamChat(message, more, onEvent) {
  await readEvents(await send("/api/chat", "POST", { message, ...more }), onEvent);
}

// Status changes of the user's orders. Ends when all orders are finished.
export async function followOrders(onEvent, signal) {
  await readEvents(await send("/api/orders/updates", "GET", undefined, signal), onEvent);
}

// Reads server-sent events. Lines that start with ":" only keep the connection open.
async function readEvents(response, onEvent) {
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let waiting = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) return;
    waiting += value;
    const events = waiting.split("\n\n");
    waiting = events.pop(); // the last piece may be only half an event
    for (const event of events) {
      if (event.startsWith("data: ")) onEvent(JSON.parse(event.slice(6)));
    }
  }
}
