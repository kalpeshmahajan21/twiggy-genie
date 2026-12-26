import { rupees } from "./money.js";

// The demo wallet holds demo money only. The screen always says "demo" next to it.

// Next to the words "Demo wallet"
export function walletLine(wallet) {
  const now = `${rupees(wallet.balance)} now`;
  if (wallet.payment === "cash") return now;
  return `${now}, ${wallet.enough ? `${rupees(wallet.balance_after)} after` : "not enough"}`;
}

export function balanceLine(profile) {
  if (!profile.wallet_limit) return "Your demo wallet is off. Demo money is not real, and there is no real payment.";
  return `Your demo wallet has ${rupees(profile.wallet_balance)} of demo money. It is not real, and there is no real payment.`;
}
