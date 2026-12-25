// Keeps one connection open while an order is on its way, and shows every status change once.

const RETRY_AFTER = 5000; // milliseconds

// open(onEvent, signal) connects to the server and resolves when the stream ends.
export function createOrderFollower({ open, onUpdate, wait }) {
  const lastStatus = {}; // order id -> the last status we showed
  let connection = null;

  async function start() {
    stop();
    const mine = new AbortController();
    connection = mine;
    let done = false;

    function handle(event) {
      if (connection !== mine) return;
      if (event.type === "done") done = true;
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
