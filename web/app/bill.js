import { walletLine } from "./wallet.js";

// The bill on the Order page. A bill with placed: true is ordered already and only waits for the map.
// A bill with old: true stays on the page until the new one is there. Nobody can order either of them.
export const isClosed = (bill) => Boolean(bill?.placed || bill?.old);

export const waits = (bill) => Boolean(bill) && !isClosed(bill);

const sameCart = (bill, cart) => cart.total === bill.total && cart.items.length === bill.items.length;

// A changed cart needs a new bill. Right after an order the cart is empty, and the bill stays until Tracking is ready.
export function billAfterCart(bill, cart, justOrdered) {
  if (!bill) return null;
  if (justOrdered && !cart.items.length) return { ...bill, placed: true };
  return sameCart(bill, cart) ? bill : { ...bill, old: true };
}

// The answer is complete. An old bill that got no new one is gone, and the page shows the cart.
export const billAfterAnswer = (bill) => (bill?.old ? null : bill);

// The word for "or just say ...", in the language of Genie's last answer
export const yesWord = (text) => (/[\u0900-\u097f]/.test(text) ? "हाँ" : /\b(hai|doon|chahiye|aap|karoon)\b/i.test(text) ? "haan" : "yes");

// Is this order update a line in the chat? While a bill waits for a yes, only Tracking shows it.
export const isNews = (status, bill) => status !== "PLACED" && !waits(bill); // Genie said PLACED herself

// Both ways to pay. wallet is null while the demo wallet is off, and then the order is cash.
// The message goes to Genie like every other message. It turns the wallet on if it is off, and she makes a new bill.
export function payChoices(wallet) {
  const isWallet = wallet?.payment === "wallet";
  return [
    { id: "wallet", name: "Demo wallet", say: "Demo wallet", note: wallet ? walletLine(wallet) : "It is off. Tap to turn on", chosen: isWallet },
    { id: "cash", name: "Cash", say: "Cash on delivery", note: "On delivery, simulated", chosen: !isWallet },
  ];
}

export function platesLine(count, minutes, km = null) {
  const plates = `${count} ${count === 1 ? "plate" : "plates"}`;
  return [plates, minutes && `about ${minutes} min`, km != null && `${km} km`].filter(Boolean).join(", ");
}
