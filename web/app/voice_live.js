// One sentence that goes to our server while the person speaks. The words come back at once.

const WAIT = 5000; // milliseconds for the final text. Then today's way is used
const timer = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));

// open() makes the WebSocket. onPartial(text, isComplete) gets the words that are not final yet. They are only for the screen and for the pause at the end.
export function createLive({ open, token, interrupted, onPartial, wait = timer }) {
  const socket = open();
  let waiting = []; // sound from before the connection was open
  let isOver = false;
  let answer, fail;
  const heard = new Promise((resolve, reject) => { answer = resolve; fail = reject; });
  heard.catch(() => {}); // it can fail before anybody waits for it

  function end(settle, value) {
    isOver = true;
    settle(value);
    socket.close();
  }
  function send(message) {
    if (isOver) return;
    if (waiting) waiting.push(message);
    else socket.send(message);
  }

  socket.onopen = () => {
    socket.send(JSON.stringify({ token, interrupted }));
    for (const message of waiting) socket.send(message);
    waiting = null;
  };
  socket.onmessage = ({ data }) => {
    const message = JSON.parse(data);
    if (message.type === "partial") onPartial(message.text, message.complete);
    if (message.type === "heard") end(answer, message);
    if (message.type === "error") end(fail, new Error(message.message));
  };
  socket.onclose = socket.onerror = () => { if (!isOver) end(fail, new Error("The connection was lost.")); };

  return {
    push: send,
    finish() {
      send(JSON.stringify({ end: true }));
      wait(WAIT).then(() => { if (!isOver) end(fail, new Error("No answer in time.")); });
      return heard;
    },
    cancel: () => { if (!isOver) end(fail, new Error("stopped")); },
  };
}

// The text of a recording: from the live connection, or with a normal upload if that did not work.
// With the backup the browser has heard it, and our server gets nothing.
export const hearWith = (upload) => async ({ live, wav, backup }, interrupted) =>
  backup ? live.finish() : (await live?.finish().catch(() => null)) ?? upload(await wav(), interrupted);
