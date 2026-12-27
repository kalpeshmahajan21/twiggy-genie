import { useEffect, useState } from "react";
import { call } from "./api";
import { withSign } from "./conversation";
import { rupees } from "./money";
import Photo from "./photo";
import { STATUS, whenText } from "./visit";

// Two lists: earlier orders and earlier chats. onAgain(order) goes through the normal chat and bill.
export default function History({ busy, onAgain, onContinue, onDeleted }) {
  const [orders, setOrders] = useState(null);
  const [chats, setChats] = useState(null);
  const [open, setOpen] = useState(null); // the chat that the user reads: {id, first_words, started_at, messages}
  const [problem, setProblem] = useState("");

  const load = () => Promise.all([call("/api/orders"), call("/api/chats")])
    .then(([past, talks]) => { setOrders(past.orders); setChats(talks.chats); })
    .catch((error) => setProblem(error.message));
  useEffect(() => { load(); }, []);

  async function read(chat) {
    try {
      setOpen({ ...chat, messages: (await call(`/api/chat?chat_id=${chat.id}`)).messages });
    } catch (error) {
      setProblem(error.message);
    }
  }

  async function remove(chat) {
    if (!window.confirm("Delete this chat? Your orders stay.")) return;
    try {
      await call(`/api/chats/${chat.id}`, "DELETE");
      setOpen(null);
      setChats((old) => old.filter((one) => one.id !== chat.id));
      onDeleted(chat.id);
    } catch (error) {
      setProblem(error.message);
    }
  }

  if (open) {
    return (
      <>
        <button className="grey back-link" onClick={() => setOpen(null)}>Back to History</button>
        <h1>{open.first_words}</h1>
        <p className="grey">{whenText(open.started_at)}</p>
        <div className="old-lines">{open.messages.map((line, index) => <div key={index} className={`line ${line.role}`}><p>{line.role === "user" ? line.text : withSign(line.text)}</p></div>)}</div>
        <div className="choices">
          <button className="main-button" disabled={busy} onClick={() => onContinue(open)}>Continue this chat</button>
          <button className="grey" disabled={busy} onClick={() => remove(open)}>Delete chat</button>
        </div>
      </>
    );
  }
  return (
    <>
      <h1>History</h1>
      {problem && <p role="alert">{problem}</p>}
      {!orders && !problem && <p className="grey">One moment...</p>}
      {orders && (
        <div className="history">
          <section>
            <h2>Orders</h2>
            {!orders.length && <p className="grey">No orders yet.</p>}
            {orders.map((order) => (
              <article className="past" key={order.id}>
                <Photo small dish={order.items[0].name} />
                <div>
                  <b>{order.items.map((item) => `${item.quantity} x ${item.name}`).join(", ")}</b>
                  <span className="grey">{order.restaurant_name}</span>
                  <span className="grey">{whenText(order.placed_at)}{order.is_sample && ", sample order"}</span>
                  <span>{rupees(order.total)}, {STATUS[order.status]}</span>
                </div>
                <button className="again" disabled={busy} onClick={() => onAgain(order)}>Order again</button>
              </article>
            ))}
          </section>
          <section>
            <h2>Chats</h2>
            {!chats.length && <p className="grey">No chats yet.</p>}
            {chats.map((chat) => (
              <button className="talk" key={chat.id} onClick={() => read(chat)}>
                <b>{chat.first_words}</b><span className="grey">{whenText(chat.started_at)}</span>
              </button>
            ))}
          </section>
        </div>
      )}
    </>
  );
}
