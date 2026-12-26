// Keeps one connection open while an order is on its way, and shows every status change once.

const RETRY_AFTER = 5000; // milliseconds

// open(onEvent, signal) connects to the server and resolves when the stream ends.
// onUpdate(text, status) is for the chat. onOrder(order) gets the whole order with its newest map. The map is null if it is cancelled.
export function createOrderFollower({ open, onUpdate, onOrder, wait }) {
  const lastStatus = {}; // order id -> the last status we showed
  const orders = {}; // order id -> the order with its map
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
        const old = orders[event.id];
        orders[event.id] = event.type === "order" ? { ...event.order, map: event.map } : { ...old, map: { ...old.map, rider: event.rider } };
        onOrder(orders[event.id]);
      }
      if (event.type !== "order" || lastStatus[event.id] === event.status) return;
      lastStatus[event.id] = event.status;
      onUpdate(event.text, event.status);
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
