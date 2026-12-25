import { distanceText } from "./location";
import { walletLine } from "./wallet";

export default function Cart({ cart, warning }) {
  const isEmpty = !cart || cart.items.length === 0;
  return (
    <aside aria-label="Cart">
      <h2>Your cart</h2>
      {isEmpty ? <p>Empty</p> : (
        <>
          <p>{cart.restaurant.name}{distanceText(cart.restaurant)}</p>
          <ul>
            {cart.items.map((item) => (
              <li key={item.dish_id}>{item.quantity} x {item.name} <span>Rs {item.line_total}</span></li>
            ))}
          </ul>
          <p>Item total: Rs {cart.item_total}<br />Delivery: Rs {cart.delivery_fee}<br />Tax: Rs {cart.tax}</p>
          <p><strong>Total: Rs {cart.total}</strong><br />Arrives in about {cart.eta_minutes} min</p>
          {cart.wallet && <p>{walletLine(cart.wallet)}</p>}
          {warning && <p role="alert" className="error">{warning}</p>}
        </>
      )}
    </aside>
  );
}
