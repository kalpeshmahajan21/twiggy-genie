export const rupees = (number) => `₹${number.toLocaleString("en-IN")}`;

const minutes = (later) => (later ? `, ${Math.abs(later)} min ${later < 0 ? "faster" : "slower"}` : "");

// The other offer of a bill in one line. Empty if there is nothing to compare.
export function dealLine(deal) {
  if (!deal) return "";
  const { other, total } = deal;
  if (!deal.same_size) return `Another size: ${other.name} at ${other.restaurant}, ${rupees(other.total)}`;
  if (deal.is_best) return "Best deal: no other open restaurant has this for less.";
  return `${rupees(total - other.total)} less at ${other.restaurant}${minutes(other.minutes_later)}`;
}
