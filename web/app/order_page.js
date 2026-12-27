import { isClosed, payChoices, platesLine } from "./bill";
import { dealLine, rupees } from "./money";
import Photo from "./photo";
import Slip from "./slip";

const plates = (items) => items.reduce((sum, item) => sum + item.quantity, 0);

// One row for each dish: its photo, name, how many and what they cost. Below them: how many plates, and how long it takes.
function Dishes({ items, minutes, km }) {
  return (
    <div className="order-rows">
      {items.map(({ dish_id, name, quantity, unit_price, line_total, rating }) => (
        <div className="order-row" key={dish_id}>
          <Photo small dish={name} />
          <span><b>{name}</b><span className="grey">{quantity} x {rupees(unit_price)}{rating ? `, ${rating} ★` : ""}</span></span>
          <b>{rupees(line_total)}</b>
        </div>
      ))}
      <p className="grey order-more">{platesLine(plates(items), minutes, km)}</p>
    </div>
  );
}

// A press is a normal message. Our server makes a new bill, and only a yes to that new bill counts.
function PayWith({ wallet, busy, onSend }) {
  return (
    <div className="pay" role="group" aria-label="Pay with">
      {payChoices(wallet).map(({ id, name, say, note, chosen }) => (
        <button key={id} aria-pressed={chosen} disabled={busy} onClick={() => !chosen && onSend(say)}><b>{name}</b><small className="grey">{note}</small></button>
      ))}
      {wallet && !wallet.enough && wallet.payment === "wallet" && <button className="grey" disabled={busy} onClick={() => onSend("Add demo money")}>Add demo money</button>}
    </div>
  );
}

// On a phone everything is below each other, on a laptop the bill is on the right, see .order-page in style.css.
function Page({ title, bill, restaurant, km, city, order = null, children }) {
  return (
    <div className="order-page">
      <h1>{title}</h1>
      <Dishes items={bill.items} minutes={bill.eta_minutes} km={km} />
      <Slip restaurant={restaurant} city={city} bill={bill} order={order} />
      {children}
    </div>
  );
}

// bill: the newest bill that waits for a yes. cart: what is in the cart without a bill. order: the newest order.
export default function OrderPage({ bill, cart, order, city, yes, busy, onSend, onTrack }) {
  if (bill) {
    const canOrder = !bill.wallet || bill.wallet.enough;
    const deal = bill.deal && !bill.deal.is_best ? bill.deal.other : null;
    return (
      <Page title="Your order" bill={bill} restaurant={bill.restaurant.name} km={bill.restaurant.km} city={city}>
        {bill.budget_warning && <p>{bill.budget_warning.replaceAll("Rs ", "₹")}.</p>}
        <PayWith wallet={bill.wallet} busy={busy || isClosed(bill)} onSend={onSend} />
        <button className="main-button" disabled={busy || isClosed(bill) || !canOrder} onClick={() => onSend("Yes")}>{bill.placed ? "Order placed" : `Place order, ${rupees(bill.total)}`}</button>
        <p className="grey or-say">or just say “{yes}”</p>
        {deal && <button className="deal grey" disabled={busy || isClosed(bill)} onClick={() => onSend(`${deal.name} from ${deal.restaurant}`, deal.dish_id)}>{dealLine(bill.deal)}</button>}
        {bill.deal?.is_best && <p className="deal grey">{dealLine(bill.deal)}</p>}
      </Page>
    );
  }
  if (cart?.items.length) {
    return (
      <Page title="Your cart" bill={cart} restaurant={cart.restaurant.name} km={cart.restaurant.km} city={city}>
        <button className="main-button" disabled={busy} onClick={() => onSend("Show me the bill")}>Go to payment</button>
      </Page>
    );
  }
  if (order) {
    return (
      <Page title={order.status === "CANCELLED" ? "Order cancelled" : "Order placed"} bill={order} restaurant={order.restaurant} city={city} order={order}>
        <button className="main-button" onClick={onTrack}>See where it is</button>
      </Page>
    );
  }
  return <><h1>Your order</h1><p>Nothing here yet. Tell Genie what you want, and the bill comes here.</p></>;
}
