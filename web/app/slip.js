// The bill as a paper slip. It is not a tax invoice. All numbers come from our server, also when they are 0.
const amount = (number) => number.toLocaleString("en-IN", { minimumFractionDigits: 2 });
const PAID = { wallet: "Demo wallet", cash: "Cash (simulated)" };

function Line({ name, children, big }) {
  return <div className={`slip-line ${big ? "total" : ""}`}><span>{name}</span><span>{children}</span></div>;
}

// order is null before ordering. Then there is no order ID yet.
export default function Slip({ restaurant, city, bill, order }) {
  const date = order ? new Date(order.steps[0].at) : new Date();
  return (
    <div className="slip-paper">
      <div className="slip">
        <div className="slip-head"><h2>{restaurant}</h2>{city}<br />via CraveGenie</div>
        <hr />
        <Line name="Date">{date.toLocaleString("en-IN", { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" })}</Line>
        <Line name="Order ID">{order ? order.id : "after you order"}</Line>
        {order?.payment && <Line name="Paid by">{PAID[order.payment]}</Line>}
        <hr />
        <div className="slip-item"><span>Item</span><span>Qty</span><span>Price</span><span>Amount</span></div>
        {bill.items.map((item) => (
          <div key={item.dish_id}>
            {item.name}
            <div className="slip-item"><span /><span>{item.quantity}</span><span>{amount(item.unit_price)}</span><span>{amount(item.line_total)}</span></div>
          </div>
        ))}
        <hr />
        <Line name="Item total">{amount(bill.item_total)}</Line>
        <Line name="Delivery">{amount(bill.delivery_fee)}</Line>
        <Line name="GST">{amount(bill.tax)}</Line>
        <hr />
        <Line name="TOTAL" big>₹{amount(bill.total)}</Line>
        <hr />
        <div className="slip-head">Thank you!</div>
      </div>
    </div>
  );
}
