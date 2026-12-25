// Keeps one connection open while an order is on its way, and shows every status change once.

const RETRY_AFTER = 5000; // milliseconds

// open(onEvent, signal) connects to the server and resolves when the stream ends.
// onUpdate(text) is for the chat. onMap(id, map) gets the newest map of an order, or null if it is cancelled.
export function createOrderFollower({ open, onUpdate, onMap, wait }) {
  const lastStatus = {}; // order id -> the last status we showed
  const maps = {}; // order id -> its map
  let connection = null;

  async function start() {
    stop();
    const mine = new AbortController();
    connection = mine;
    let done = false;

    function handle(event) {
      if (connection !== mine) return;
      if (event.type === "done") done = true;
      if (event.type === "order" || event.type === "rider") {
        maps[event.id] = event.type === "order" ? event.map : { ...maps[event.id], rider: event.rider };
        onMap(event.id, maps[event.id]);
      }
      if (event.type !== "order" || lastStatus[event.id] === event.status) return;
      lastStatus[event.id] = event.status;
      onUpdate(event.text);
    }

    while (connection === mine && !done) {
      try {
        await open(handle, mine.signal);
      } catch (problem) {
        if (problem.status === 401) return;
      }
      if (connection === mine && !done) await wait(RETRY_AFTER);
    }
  }

  function stop() {
    connection?.abort();
    connection = null;
  }

  return { start, stop };
}
