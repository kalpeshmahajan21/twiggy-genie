// Accounts from before the question for a name: the home page asks once. "Not now" is an answer too.
const ASKED = "cravegenie_name_asked";

// A demo user has no email. store is only for the tests.
export function asksForName(profile, store) {
  if (!profile?.email || profile.name || profile.nickname) return false;
  try {
    return !(store ?? localStorage).getItem(ASKED);
  } catch {
    return false; // a browser without storage would ask again and again
  }
}

export function markNameAsked(store) {
  try {
    (store ?? localStorage).setItem(ASKED, "yes");
  } catch {} // see asksForName
}
