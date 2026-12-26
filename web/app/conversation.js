import { dishesUnder, shortAnswer } from "./answers";
import { BillCard, DishCards } from "./cards";
import Suggestions from "./suggestions";

// All lines of the chat. The steps that Genie takes stay visible.
export default function Conversation({ lines, suggested, busy, hasAllergy, onSend }) {
  const isEmpty = lines.every((line) => line.role === "update"); // nobody has said anything yet
  return (
    <div className="lines" aria-live="polite">
      {isEmpty && <div className="line assistant"><p>What are you craving? English, Hindi and Hinglish all work.</p></div>}
      {isEmpty && <Suggestions suggested={suggested} busy={busy} onChoose={onSend} />}
      {lines.map((line, index) => {
        if (line.role === "dishes") return null; // shown under the answer that mentions them
        if (line.role === "bill") return <BillCard key={index} bill={line.bill} warning={line.bill.budget_warning} hasAllergy={hasAllergy} />;
        const text = line.role === "assistant" ? shortAnswer({ text: line.text, bill: lines[index - 1]?.role === "bill" }) : line.text;
        return (
          <div key={index} className={`line ${line.role}`}>
            <p>{text}{line.details && ` (${line.details})`}{line.state === "running" && "..."}</p>
            {line.role === "assistant" && <DishCards dishes={dishesUnder(lines, index)} hasAllergy={hasAllergy} busy={busy} onChoose={onSend} />}
          </div>
        );
      })}
      {busy && <p className="line tool">Thinking...</p>}
    </div>
  );
}
