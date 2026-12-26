import { Logo } from "./genie";
import { Bag, Bubble, Clock, House, Person, Pin } from "./icons";

const TABS = [["home", "Home", House], ["chat", "Chat", Bubble], ["order", "Order", Bag], ["tracking", "Tracking", Pin], ["history", "History", Clock]];

// news: the pages that have something waiting. They get a dot.
// The chat has a tab only on a phone or tablet, and the history only on a laptop: on a phone it is a button in the chat.
export default function TopBar({ page, news, city, name, onGo }) {
  const shown = page === "results" ? "home" : page;
  return (
    <>
      <header className="top">
        <span className="brand"><Logo />CraveGenie</span>
        <button className="place" onClick={() => onGo("profile")} aria-label={`Your city: ${city ?? "loading"}. Change it`}><Pin />{city}</button>
        <button className="me" onClick={() => onGo("profile")} aria-label="Your profile">{name ? name[0].toUpperCase() : <Person />}</button>
      </header>
      <nav className="tabs" aria-label="Pages">
        {TABS.map(([id, label, Icon]) => (
          <button key={id} className={`tab-${id}`} aria-current={shown === id ? "page" : undefined} onClick={() => onGo(id)}>
            <Icon />{label}{news.includes(id) && shown !== id && <i role="img" aria-label="new" />}
          </button>
        ))}
      </nav>
    </>
  );
}
