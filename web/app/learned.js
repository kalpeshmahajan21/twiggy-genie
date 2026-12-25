// One line of "What Genie learned": what, why, and the marks.
export function factLine({ text, reason, saved, is_sample }) {
  const marks = [saved && "your usual", is_sample && "sample history"].filter(Boolean);
  return `${text}. ${reason}${marks.length ? ` (${marks.join(", ")})` : ""}`;
}

export const forgetPath = (key) => `/api/me/learned/${encodeURIComponent(key)}`;
