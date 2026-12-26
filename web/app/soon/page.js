import Link from "next/link";
import { PLANS } from "../plans";

export default function SoonPage() {
  return (
    <main className="soon">
      <h1>Coming soon</h1>
      <p className="grey">Not working yet. This is what we want to build next.</p>
      <ul>
        {PLANS.map(([name, text]) => <li key={name}><strong>{name}</strong><span className="grey">{text}</span></li>)}
      </ul>
      <Link href="/profile">Back to your profile</Link>
    </main>
  );
}
