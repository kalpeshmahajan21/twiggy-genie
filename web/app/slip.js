// The bill as a paper slip. It is not a tax invoice. All numbers come from our server, also when they are 0.
// On a phone it is short. "large" lines are only for a wide screen and "short" lines only for a phone, see style.css.
const amount = (number) => number.toLocaleString("en-IN", { minimumFractionDigits: 2 });
const PAID = { wallet: "Demo wallet", cash: "Cash (simulated)" };

function Line({ name, children, className = "" }) {
  return <div className={`slip-line ${className}`}><span>{name}</span><span>{children}</span></div>;
}

// order is null before ordering. Then there is no order ID yet.
export default function Slip({ restaurant, city, bill, order }) {
  const date = (order ? new Date(order.steps[0].at) : new Date()).toLocaleString("en-IN", { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" });
  return (
    <div className="slip-paper">
      <div className="slip">
        <div className="slip-head"><h2>{restaurant}</h2>{city}</div>
        <hr />
        <Line className="short" name={date}>{order ? order.id : "not ordered yet"}</Line>
        <Line className="large" name="Date">{date}</Line>
        <Line className="large" name="Order ID">{order ? order.id : "after you order"}</Line>
        {order && <Line className="large" name="Paid by">{PAID[order.payment ?? "cash"]}</Line>}
        <hr />
        <div className="slip-item large"><span>Item</span><span>Qty</span><span>Price</span><span>Amount</span></div>
        {bill.items.map((item) => (
          <div key={item.dish_id}>
            <Line className="short" name={`${item.quantity} x ${item.name}`}>{amount(item.line_total)}</Line>
            <div className="large">
              {item.name}
              <div className="slip-item"><span /><span>{item.quantity}</span><span>{amount(item.unit_price)}</span><span>{amount(item.line_total)}</span></div>
            </div>
          </div>
        ))}
        <hr />
        <Line className="large" name="Item total">{amount(bill.item_total)}</Line>
        <Line name="Delivery">{amount(bill.delivery_fee)}</Line>
        <Line name="GST">{amount(bill.tax)}</Line>
        <hr />
        <Line className="total" name="TOTAL">₹{amount(bill.total)}</Line>
        <hr />
        <div className="slip-head">Thank you!</div>
      </div>
    </div>
  );
}
