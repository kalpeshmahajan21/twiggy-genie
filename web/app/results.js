import { useState } from "react";
import { arrange, awayLine, choicesLine, countLine, kindsLine, tagOf, tagsOf } from "./dish_sort";
import { Back } from "./icons";
import { rupees } from "./money";
import Photo from "./photo";
import { PHOTO_NOTE } from "./photos";

const SORTS = [["top", "Top rated"], ["low", "Low rated"], ["price", "Lowest price"]];

function Result({ dish, tag, glows, busy, onAsk }) {
  return (
    <button className={`found ${glows ? "glow" : ""}`} disabled={busy} onClick={() => onAsk(`${dish.name} from ${dish.restaurant}`, dish.dish_id)}>
      <Photo small dish={dish.name} />
      <span>
        {tag && <small className="tag">{tag}</small>}
        <strong>{dish.name}</strong>
        <span className="grey">{dish.restaurant}</span>
        <span className="grey">{awayLine(dish)}</span>
      </span>
      <span className="right"><b className="price">{rupees(dish.price)}</b><span className="grey">{dish.rating} ★</span></span>
    </button>
  );
}

// Several different dishes, such as "Chinese food". A tap says the name, and then Genie asks which one of that dish.
export function Kinds({ list, glow, busy, hasAllergy, onAsk, onBack }) {
  return (
    <>
      <div className="title"><button className="round plain" onClick={onBack} aria-label="Back to the home page"><Back /></button><h1>{list.title}</h1></div>
      <p className="grey count" role="status">{kindsLine(list)}</p>
      <div className={`kinds ${list.kinds.some((kind) => kind.dish_id === glow) ? "lit" : ""}`}>
        {list.kinds.map((kind) => (
          <button key={kind.name} className={`found dish-kind ${kind.dish_id === glow ? "glow" : ""}`} disabled={busy} onClick={() => onAsk(kind.name)}>
            <Photo small dish={kind.name} />
            <span><strong>{kind.name}</strong><span className="grey">{choicesLine(kind)}</span></span>
            <span className="right"><span className="grey">from</span><b className="price">{rupees(kind.price)}</b></span>
          </button>
        ))}
      </div>
      {hasAllergy && <p className="note grey">{PHOTO_NOTE}</p>}
    </>
  );
}

// glow: the dish that Genie is naming right now, see glow.js.
// Everything that Genie's last search found. Every dish passed the same checks as an order. The buttons only sort what is here.
export default function Results({ list, glow, busy, hasAllergy, onAsk, onBack, onLocate, locating }) {
  const inBudget = list.budget != null && list.dishes.some((dish) => dish.price <= list.budget);
  const [sort, setSort] = useState(null); // until a button is pressed the first cards are the dishes that Genie names
  const [cheapOnly, setCheapOnly] = useState(inBudget);
  const budget = cheapOnly ? list.budget : null;
  const dishes = arrange(list.dishes, sort, budget, list.named);
  const tags = tagsOf(dishes);
  const isLow = (sort ?? list.sort) === "low";
  const tagFor = (dish, i) => (i === 0 && (sort || isLow) ? tagOf(sort ?? "low", budget) : tags[dish.dish_id] ?? (dish.dish_id === list.pick ? "Genie’s choice" : ""));
  return (
    <>
      <div className="title"><button className="round plain" onClick={onBack} aria-label="Back to the home page"><Back /></button><h1>{list.title}</h1></div>
      <div className="chips" role="group" aria-label="Sort the dishes">
        {SORTS.map(([id, label]) => <button key={id} aria-pressed={sort === id} onClick={() => setSort(id)}>{label}</button>)}
        {inBudget && <button aria-pressed={cheapOnly} onClick={() => setCheapOnly(!cheapOnly)}>Under {rupees(list.budget)}</button>}
      </div>
      <p className="grey count from">
        <span role="status">{countLine(dishes)}</span>
        {list.measured_from && <span>Distance from {list.measured_from}. <button disabled={busy || Boolean(locating)} onClick={onLocate}>Use my location</button></span>}
      </p>
      {locating && <p role="status" className="grey">{locating}</p>}
      <div className={`found-list ${dishes.some((dish) => dish.dish_id === glow) ? "lit" : ""}`}>
        {dishes.map((dish, i) => <Result key={dish.dish_id} dish={dish} tag={tagFor(dish, i)} glows={dish.dish_id === glow} busy={busy} onAsk={onAsk} />)}
      </div>
      {hasAllergy && <p className="note grey">{PHOTO_NOTE}</p>}
    </>
  );
}
