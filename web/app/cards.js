import { dealLine, rupees } from "./money";
import Photo from "./photo";
import { PHOTO_NOTE } from "./photos";
import { distanceText } from "./location";
import { walletLine } from "./wallet";

export function DishCards({ dishes, hasAllergy, busy, onChoose }) {
  if (!dishes.length) return null;
  return (
    <div className="results">
      {dishes.map((dish) => (
        <button key={dish.dish_id} className="result" disabled={busy} onClick={() => onChoose(`${dish.name} from ${dish.restaurant}`)}>
          <Photo dish={dish.name} />
          <span><b>{dish.name}</b><span className="grey">{dish.restaurant}, {rupees(dish.price)}</span></span>
        </button>
      ))}
      {hasAllergy && <p className="note grey">{PHOTO_NOTE}</p>}
    </div>
  );
}

// Everything the customer has to check before a yes. bill is a cart, or a cart with the wallet and the other offer.
export function BillCard({ bill, warning, hasAllergy }) {
  const deal = dealLine(bill.deal);
  return (
    <div className="bill">
      {bill.items.map((item) => (
        <div key={item.dish_id} className="bill-item">
          <Photo dish={item.name} />
          <span>{item.quantity} x {item.name}</span>
          <span>{rupees(item.line_total)}</span>
        </div>
      ))}
      <p className="grey">{bill.restaurant.name}{distanceText(bill.restaurant)}, about {bill.eta_minutes} min</p>
      <p className="grey ends"><span>Delivery {rupees(bill.delivery_fee)}</span><span>Tax {rupees(bill.tax)}</span></p>
      <p className="ends total"><b>Total</b><b>{rupees(bill.total)}</b></p>
      {bill.wallet && <p className="grey">{walletLine(bill.wallet).replaceAll("Rs ", "₹")}</p>}
      {deal && <p>{deal}</p>}
      {warning && <p role="alert"><b>{warning}</b></p>}
      {hasAllergy && <p className="note grey">{PHOTO_NOTE}</p>}
    </div>
  );
}
