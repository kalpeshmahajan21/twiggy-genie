import { distanceText } from "./location";

// Buttons for an empty chat. A press only sends a normal message, so every check stays the same.
export default function Suggestions({ suggested, busy, onChoose }) {
  if (!suggested) return null;
  const { usual, meal, dishes } = suggested;
  return (
    <div className="suggestions">
      {usual?.can_order && (
        <button disabled={busy} onClick={() => onChoose("My usual, please")}>
          Your usual? {usual.quantity} x {usual.name} from {usual.restaurant}, Rs {usual.price * usual.quantity}
        </button>
      )}
      {usual && !usual.can_order && <p>Your usual {usual.name} is not possible now: {usual.reasons.join(", ")}.</p>}
      {dishes.length > 0 && <p>Good for {meal}:</p>}
      {dishes.map((dish) => (
        <button key={dish.dish_id} disabled={busy} onClick={() => onChoose(`${dish.name} from ${dish.restaurant}`)}>
          {dish.name} from {dish.restaurant}, Rs {dish.price}, {dish.eta_minutes} min{distanceText(dish)}
        </button>
      ))}
    </div>
  );
}
