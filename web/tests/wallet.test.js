import assert from "node:assert/strict";
import { test } from "node:test";

import { balanceLine, walletLine } from "../app/wallet.js";

test("the cart shows the demo money now and after the order", () => {
  const wallet = { payment: "wallet", balance: 2000, balance_after: 1728, enough: true };
  assert.equal(walletLine(wallet), "₹2,000 now, ₹1,728 after");
  assert.equal(walletLine({ ...wallet, balance: 120, balance_after: null, enough: false }), "₹120 now, not enough");
  assert.equal(walletLine({ ...wallet, payment: "cash", balance_after: 2000 }), "₹2,000 now");
});

test("the profile always calls it demo money", () => {
  assert.match(balanceLine({ wallet_limit: 2000, wallet_balance: 1657 }), /₹1,657 of demo money/);
  assert.match(balanceLine({ wallet_limit: null, wallet_balance: null }), /off/);
});
