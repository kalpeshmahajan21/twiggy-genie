import Link from "next/link";
import { Logo } from "./genie";
import { Person, Pin } from "./icons";

export default function TopBar({ city, name, onProfile, onChat }) {
  return (
    <header className="top">
      <span className="brand"><Logo />CraveGenie</span>
      <button className="place" onClick={onProfile} aria-label={`Your city: ${city ?? "loading"}. Change it`}><Pin />{city}</button>
      <nav>
        <Link href="/why">Why Engine</Link>
        <button onClick={onProfile}>What Genie learned</button>
      </nav>
      <button className="to-chat" onClick={onChat}>Chat</button>
      <button className="me" onClick={onProfile} aria-label="Your profile">{name ? name[0].toUpperCase() : <Person />}</button>
    </header>
  );
}
