import { distanceText } from "./location";
import { rupees } from "./money";
import Photo from "./photo";

// Buttons for an empty chat. A press only sends a normal message, so every check stays the same.
export default function Suggestions({ suggested, busy, onChoose }) {
  if (!suggested) return null;
  const { usual, meal, dishes } = suggested;
  return (
    <div className="results">
      {usual?.can_order && ( // on a tablet and a laptop the home page has it
        <button className="result phone-only" disabled={busy} onClick={() => onChoose("My usual, please")}>
          <Photo small dish={usual.name} />
          <span><b>Your usual: {usual.name}</b><span className="grey">{usual.restaurant}, {rupees(usual.price * usual.quantity)}</span></span>
        </button>
      )}
      {dishes.length > 0 && <p className="grey">Good for {meal}:</p>}
      {dishes.map((dish) => (
        <button key={dish.dish_id} className="result" disabled={busy} onClick={() => onChoose(`${dish.name} from ${dish.restaurant}`)}>
          <Photo small dish={dish.name} />
          <span><b>{dish.name}</b><span className="grey">{dish.restaurant}, {rupees(dish.price)}, {dish.eta_minutes} min{distanceText(dish)}</span></span>
        </button>
      ))}
    </div>
  );
}
