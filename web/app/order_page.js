import { dealLine, rupees } from "./money";
import Slip from "./slip";
import { walletLine } from "./wallet";

function PayWith({ wallet, busy, onSend }) {
  // A press is a normal message. Our server makes a new bill, and only a yes to that new bill counts.
  const choice = (id, name, note, message) => (
    <button className="choice" aria-pressed={wallet.payment === id} disabled={busy} onClick={() => wallet.payment !== id && onSend(message)}>
      <span><b>{name}</b><small className="grey">{note}</small></span><i />
    </button>
  );
  return (
    <>
      <h2>Pay with</h2>
      {choice("wallet", "Demo wallet", walletLine(wallet), "Demo wallet")}
      {choice("cash", "Cash on delivery", "Simulated", "Cash on delivery")}
      {!wallet.enough && wallet.payment === "wallet" && <button className="grey" disabled={busy} onClick={() => onSend("Add demo money")}>Add demo money</button>}
    </>
  );
}

// bill: the newest bill that waits for a yes. cart: what is in the cart without a bill. order: the newest order.
export default function OrderPage({ bill, cart, order, city, busy, onSend, onTrack }) {
  if (bill) {
    const canOrder = !bill.wallet || bill.wallet.enough;
    const deal = bill.deal && !bill.deal.is_best ? bill.deal.other : null;
    return (
      <div className="pay">
        <Slip restaurant={bill.restaurant.name} city={city} bill={bill} order={null} />
        <div className="how">
          <h1>Your order</h1>
          {bill.budget_warning && <p>{bill.budget_warning.replaceAll("Rs ", "₹")}.</p>}
          {bill.wallet && <PayWith wallet={bill.wallet} busy={busy} onSend={onSend} />}
          <button className="main-button" disabled={busy || !canOrder} onClick={() => onSend("Yes")}>Place order, {rupees(bill.total)}</button>
          <p className="grey or-say">or just say “हाँ”</p>
          {deal && <button className="deal grey" disabled={busy} onClick={() => onSend(`${deal.name} from ${deal.restaurant}`, deal.dish_id)}>{dealLine(bill.deal)}</button>}
          {bill.deal?.is_best && <p className="deal grey">{dealLine(bill.deal)}</p>}
        </div>
      </div>
    );
  }
  if (cart?.items.length) {
    return (
      <div className="pay">
        <Slip restaurant={cart.restaurant.name} city={city} bill={cart} order={null} />
        <div className="how"><h1>Your cart</h1><button className="main-button" disabled={busy} onClick={() => onSend("Show me the bill")}>Go to payment</button></div>
      </div>
    );
  }
  if (order) {
    return (
      <div className="pay">
        <Slip restaurant={order.restaurant} city={city} bill={order} order={order} />
        <div className="how"><h1>{order.status === "CANCELLED" ? "Order cancelled" : "Order placed"}</h1><button className="main-button" onClick={onTrack}>See where it is</button></div>
      </div>
    );
  }
  return <><h1>Your order</h1><p>Nothing here yet. Tell Genie what you want, and the bill comes here.</p></>;
}
