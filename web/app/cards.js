import { rupees } from "./money";
import Photo from "./photo";

// The dishes that an answer names, for a phone in the chat. A laptop shows the whole list next to the chat.
export function DishCards({ dishes, busy, onChoose }) {
  if (!dishes.length) return null;
  return (
    <div className="results small-only">
      {dishes.map((dish) => (
        <button key={dish.dish_id} className="result" disabled={busy} onClick={() => onChoose(`${dish.name} from ${dish.restaurant}`, dish.dish_id)}>
          <Photo small dish={dish.name} />
          <span><b>{dish.name}</b><span className="grey">{dish.restaurant}, {rupees(dish.price)}</span></span>
        </button>
      ))}
    </div>
  );
}
