import { walletLine } from "./wallet.js";

// The bill on the Order page. A bill with placed: true is ordered already and only waits for the map.

export const waits = (bill) => Boolean(bill) && !bill.placed;

const sameCart = (bill, cart) => cart.total === bill.total && cart.items.length === bill.items.length;

// A changed cart needs a new bill. Right after an order the cart is empty, and the bill stays until Tracking is ready.
export function billAfterCart(bill, cart, justOrdered) {
  if (!bill) return null;
  if (justOrdered && !cart.items.length) return { ...bill, placed: true };
  return sameCart(bill, cart) ? bill : null;
}

// Is this order update a line in the chat? While a bill waits for a yes, only Tracking shows it.
export const isNews = (status, bill) => status !== "PLACED" && !waits(bill); // Genie said PLACED herself

// Both ways to pay. wallet is null while the demo wallet is off, and then the order is cash.
// The message goes to Genie like every other message. It turns the wallet on if it is off, and she makes a new bill.
export function payChoices(wallet) {
  const isWallet = wallet?.payment === "wallet";
  return [
    { id: "wallet", name: "Demo wallet", note: wallet ? walletLine(wallet) : "It is off. ₹2,000 of demo money", chosen: isWallet, turnOn: !wallet },
    { id: "cash", name: "Cash on delivery", note: "Simulated", chosen: !isWallet, turnOn: false },
  ];
}

export function platesLine(count, minutes, km = null) {
  const plates = `${count} ${count === 1 ? "plate" : "plates"}`;
  return [plates, minutes && `about ${minutes} min`, km != null && `${km} km`].filter(Boolean).join(", ");
}
