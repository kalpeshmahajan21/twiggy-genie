import { useState } from "react";
import { arrange, countLine, tagOf } from "./dish_sort";
import { Back } from "./icons";
import { rupees } from "./money";
import Photo from "./photo";
import { PHOTO_NOTE } from "./photos";

const SORTS = [["top", "Top rated"], ["low", "Low rated"], ["price", "Lowest price"]];

function Result({ dish, tag, first, busy, onAsk }) {
  return (
    <button className={`found ${first ? "pick" : ""}`} disabled={busy} onClick={() => onAsk(`${dish.name} from ${dish.restaurant}`, dish.dish_id)}>
      <Photo dish={dish.name} />
      <span>
        {tag && <small className="tag">{tag}</small>}
        <strong>{dish.name}</strong>
        <span className="grey">{dish.restaurant}, {dish.restaurant_rating} ★</span>
        <span className="grey">{dish.eta_minutes} min{dish.distance_km != null && `, ${dish.distance_km} km`}</span>
        <span className="ends"><b className="price">{rupees(dish.price)}</b><b>{dish.rating} ★</b></span>
      </span>
    </button>
  );
}

// Everything that Genie's last search found. Every dish passed the same checks as an order. The buttons only sort what is here.
export default function Results({ list, busy, hasAllergy, onAsk, onBack }) {
  const inBudget = list.budget != null && list.dishes.some((dish) => dish.price <= list.budget);
  const [sort, setSort] = useState(list.sort);
  const [cheapOnly, setCheapOnly] = useState(inBudget);
  const budget = cheapOnly ? list.budget : null;
  const dishes = arrange(list.dishes, sort, budget);
  const tagFor = (dish, i) => (i === 0 ? tagOf(sort, budget) : dish.dish_id === list.pick ? "Genie’s choice" : "");
  return (
    <>
      <div className="title"><button className="round plain" onClick={onBack} aria-label="Back to the home page"><Back /></button><h1>{list.title}</h1></div>
      <div className="chips" role="group" aria-label="Sort the dishes">
        {SORTS.map(([id, label]) => <button key={id} aria-pressed={sort === id} onClick={() => setSort(id)}>{label}</button>)}
        {inBudget && <button aria-pressed={cheapOnly} onClick={() => setCheapOnly(!cheapOnly)}>Under {rupees(list.budget)}</button>}
      </div>
      <p className="grey count" role="status">{countLine(dishes)}</p>
      <div className="found-list">
        {dishes.map((dish, i) => <Result key={dish.dish_id} dish={dish} tag={tagFor(dish, i)} first={i === 0} busy={busy} onAsk={onAsk} />)}
      </div>
      {hasAllergy && <p className="note grey">{PHOTO_NOTE}</p>}
    </>
  );
}
