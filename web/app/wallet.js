// The demo wallet holds demo money only. Every line says so.
const rupees = (amount) => `Rs ${amount.toLocaleString("en-IN")}`;

export function walletLine(wallet) {
  if (wallet.payment === "cash") return "Cash on delivery (simulated)";
  if (!wallet.enough) return `Demo wallet: only ${rupees(wallet.balance)} of demo money, not enough`;
  return `Demo wallet: ${rupees(wallet.balance)} of demo money now, ${rupees(wallet.balance_after)} after this order`;
}

export function balanceLine(profile) {
  if (!profile.wallet_limit) return "Your demo wallet is off. Demo money is not real, and there is no real payment.";
  return `Your demo wallet has ${rupees(profile.wallet_balance)} of demo money. It is not real, and there is no real payment.`;
}
