// Every page next to the chat has its own address, so Back and refresh work.
export const PAGES = ["results", "chat", "order", "tracking", "history", "profile"]; // and home, which is "/"

export const pathOf = (page) => (page === "home" ? "/" : `/${page}`);

export function pageOf(path) {
  const page = path.split("/")[1];
  return PAGES.includes(page) ? page : "home";
}
