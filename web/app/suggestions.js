// Buttons for an empty chat. A press only sends a normal message, so every check stays the same.
export default function Suggestions({ suggested, busy, onChoose }) {
  const usual = suggested?.usual;
  if (!usual) return null;
  if (!usual.can_order) return <p>Your usual {usual.name} is not possible now: {usual.reasons.join(", ")}.</p>;
  return (
    <p>
      <button disabled={busy} onClick={() => onChoose("My usual, please")}>
        Your usual? {usual.quantity} x {usual.name} from {usual.restaurant}, Rs {usual.price * usual.quantity}
      </button>
    </p>
  );
}
