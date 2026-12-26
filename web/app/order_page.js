import { isClosed, payChoices, platesLine } from "./bill";
import { dealLine, rupees } from "./money";
import Photo from "./photo";
import Slip from "./slip";

const plates = (items) => items.reduce((sum, item) => sum + item.quantity, 0);

// One dish: a large photo. Several dishes: a row with a photo for each.
function Dishes({ bill, city }) {
  const [first, ...others] = bill.items;
  if (others.length) {
    return (
      <div className="order-dishes">
        {bill.items.map((item) => (
          <div className="order-row" key={item.dish_id}>
            <Photo dish={item.name} />
            <span><b>{item.name}</b><span className="grey">{platesLine(item.quantity, null)}</span></span>
            <b>{item.rating} ★</b>
          </div>
        ))}
        <p className="grey">{bill.restaurant.name}, {city}<br />{platesLine(plates(bill.items), bill.eta_minutes, bill.restaurant.km)}</p>
      </div>
    );
  }
  return (
    <>
      <div className="order-photo"><Photo dish={first.name} /></div>
      <div className="order-dish">
        <span><b>{first.name}</b><span className="grey">{bill.restaurant.name}, {city}<br />{platesLine(first.quantity, bill.eta_minutes, bill.restaurant.km)}</span></span>
        <b>{first.rating} ★</b>
      </div>
    </>
  );
}

// A press is a normal message. Our server makes a new bill, and only a yes to that new bill counts.
function PayWith({ wallet, busy, onSend }) {
  return (
    <>
      <h2>Pay with</h2>
      {payChoices(wallet).map(({ id, name, note, chosen, turnOn }) => (
        <button key={id} className="choice" aria-pressed={chosen} disabled={busy} onClick={() => !chosen && onSend(name)}>
          <span><b>{name}</b><small className="grey">{note}</small></span>{turnOn ? <u>Turn on</u> : <i />}
        </button>
      ))}
      {wallet && !wallet.enough && wallet.payment === "wallet" && <button className="grey" disabled={busy} onClick={() => onSend("Add demo money")}>Add demo money</button>}
    </>
  );
}

function Bill({ title, ...slip }) {
  return <div className="bill"><h1>{title}</h1><Slip {...slip} /></div>;
}

// bill: the newest bill that waits for a yes. cart: what is in the cart without a bill. order: the newest order.
export default function OrderPage({ bill, cart, order, city, yes, busy, onSend, onTrack }) {
  if (bill) {
    const canOrder = !bill.wallet || bill.wallet.enough;
    const deal = bill.deal && !bill.deal.is_best ? bill.deal.other : null;
    return (
      <div className="pay">
        <div className="how">
          <Dishes bill={bill} city={city} />
          {bill.budget_warning && <p>{bill.budget_warning.replaceAll("Rs ", "₹")}.</p>}
          <PayWith wallet={bill.wallet} busy={busy || isClosed(bill)} onSend={onSend} />
          <button className="main-button" disabled={busy || isClosed(bill) || !canOrder} onClick={() => onSend("Yes")}>{bill.placed ? "Order placed" : `Place order, ${rupees(bill.total)}`}</button>
          <p className="grey or-say">or just say “{yes}”</p>
          {deal && <button className="deal grey" disabled={busy || isClosed(bill)} onClick={() => onSend(`${deal.name} from ${deal.restaurant}`, deal.dish_id)}>{dealLine(bill.deal)}</button>}
          {bill.deal?.is_best && <p className="deal grey">{dealLine(bill.deal)}</p>}
        </div>
        <Bill title="Your order" restaurant={bill.restaurant.name} city={city} bill={bill} order={null} />
      </div>
    );
  }
  if (cart?.items.length) {
    return (
      <div className="pay">
        <div className="how"><Dishes bill={cart} city={city} /><button className="main-button" disabled={busy} onClick={() => onSend("Show me the bill")}>Go to payment</button></div>
        <Bill title="Your cart" restaurant={cart.restaurant.name} city={city} bill={cart} order={null} />
      </div>
    );
  }
  if (order) {
    return (
      <div className="pay">
        <div className="how"><Dishes bill={{ ...order, restaurant: { name: order.restaurant } }} city={city} /><button className="main-button" onClick={onTrack}>See where it is</button></div>
        <Bill title={order.status === "CANCELLED" ? "Order cancelled" : "Order placed"} restaurant={order.restaurant} city={city} bill={order} order={order} />
      </div>
    );
  }
  return <><h1>Your order</h1><p>Nothing here yet. Tell Genie what you want, and the bill comes here.</p></>;
}
