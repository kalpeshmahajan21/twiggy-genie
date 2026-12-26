// Which chat this visit belongs to. The browser keeps sessionStorage for one tab: a refresh keeps the chat, a new visit starts a new one.
const CHAT = "cravegenie_chat";

export const rememberChat = (id, store = sessionStorage) => store.setItem(CHAT, id);
export const forgetChat = (store = sessionStorage) => store.removeItem(CHAT);

// Returns {id, messages}. call is the function from api.js.
export async function startVisit(call, store = sessionStorage) {
  const old = store.getItem(CHAT);
  if (old) {
    try {
      return { id: Number(old), messages: (await call(`/api/chat?chat_id=${old}`)).messages };
    } catch (problem) {
      if (problem.status !== 404) throw problem; // 404: it was deleted, or it belongs to somebody else
    }
  }
  const { id } = await call("/api/chats", "POST");
  rememberChat(id, store);
  return { id, messages: [] };
}

const DAY = { day: "numeric", month: "short" };
const TIME = { hour: "numeric", minute: "2-digit" };

// "Today, 5:16 pm", "Yesterday, 9:05 am" or "3 Dec, 1:20 pm"
export function whenText(iso, now = new Date()) {
  const date = new Date(iso);
  const days = Math.round((new Date(now).setHours(0, 0, 0, 0) - new Date(date).setHours(0, 0, 0, 0)) / 86400000);
  const day = days === 0 ? "Today" : days === 1 ? "Yesterday" : date.toLocaleDateString("en-IN", DAY);
  return `${day}, ${date.toLocaleTimeString("en-IN", TIME)}`;
}

export const STATUS = {
  PLACED: "Placed", ACCEPTED: "Accepted", PREPARING: "Preparing", OUT_FOR_DELIVERY: "On its way", DELIVERED: "Delivered", CANCELLED: "Cancelled",
};

// The opening film plays only on the first visit in this browser. If the browser keeps nothing, there is no film, or it would play every time.
const VISITED = "cravegenie_visited";
export function isFirstVisit(store) {
  try {
    return !(store ?? localStorage).getItem(VISITED);
  } catch {
    return false;
  }
}
export function markVisited(store) {
  try {
    (store ?? localStorage).setItem(VISITED, "yes");
  } catch {} // then isFirstVisit is false too
}
