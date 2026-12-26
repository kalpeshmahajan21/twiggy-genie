import { BillCard } from "./cards";
import { rupees } from "./money";

// One line with the total. A press shows all of it.
export default function Cart({ cart, warning }) {
  if (!cart?.items.length) return null;
  const pieces = cart.items.reduce((sum, item) => sum + item.quantity, 0);
  return (
    <details className="cart">
      <summary><b>Your cart</b><span className="grey">{pieces} {pieces === 1 ? "item" : "items"}</span><b>{rupees(cart.total)}</b></summary>
      <BillCard bill={cart} warning={warning} />
    </details>
  );
}
