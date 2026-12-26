import { dishesUnder, wordsSaid } from "./answers";
import { DishCards } from "./cards";
import Suggestions from "./suggestions";

export const withSign = (text) => text.replace(/\bRs\.? ?(?=\d)/g, "₹");

// All words of the chat. partial: what the user is saying right now. said: how much of the newest answer Genie has already said, from 0 to 1.
export default function Conversation({ lines, name, suggested, busy, partial, said, onSend, onSeeAll }) {
  const isEmpty = lines.every((line) => line.role === "update"); // nobody has said anything yet
  const newest = lines.findLastIndex((line) => line.role === "assistant");
  const asked = lines.findLastIndex((line) => line.role === "user");
  const isNew = newest > asked;
  const found = lines.slice(asked + 1).findLast((line) => line.role === "dishes" && line.title);
  return (
    <div className="lines" aria-live="polite">
      {isEmpty && <div className="line assistant"><p>Hi{name && ` ${name}`}! What are you craving?</p></div>}
      {isEmpty && <div className="small-only"><Suggestions suggested={suggested} busy={busy} onChoose={onSend} /></div>}
      {lines.map((line, index) => {
        if (line.role === "dishes" || (line.role === "tool" && line.state === "done")) return null; // the pages show what came out
        const text = index === newest && isNew ? wordsSaid(line.text, said) : line.text;
        if (!text) return null;
        return (
          <div key={index} className={`line ${line.role}`}>
            <p className={line.understood && "heard"}>{line.role === "user" ? text : withSign(text)}{line.state === "running" && "..."}</p>
            {line.understood && <b className="understood">{line.understood}</b>}
            {line.role === "assistant" && !busy && <DishCards dishes={dishesUnder(lines, index)} busy={busy} onChoose={onSend} />}
            {index === newest && !busy && isNew && found && <button className="see-all small-only" onClick={onSeeAll}>See all {found.dishes.length} dishes</button>}
          </div>
        );
      })}
      {partial && <div className="line user" aria-hidden="true"><p>{partial}<i className="cursor" /></p></div>}
      {busy && <p className="line tool">One moment...</p>}
    </div>
  );
}
