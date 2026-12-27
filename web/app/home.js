import { useState } from "react";
import { greeting, titleOf } from "./greeting";
import { rupees } from "./money";
import Photo from "./photo";
import { PHOTO_NOTE } from "./photos";

const away = ({ distance_km }) => (distance_km == null ? "" : ` ${distance_km} km`);
const SHOWN = 5; // cards of a row before "See all", on a wide screen
const KINDS = { veg: "Vegetarian", egg: "With egg", nonveg: "Not vegetarian" };

function Dish({ dish, first, busy, onAsk }) {
  return (
    <button className="card" disabled={busy} onClick={() => onAsk(`${dish.name} from ${dish.restaurant}`, dish.dish_id)}>
      <Photo first={first} dish={dish.name} />
      <b><i className={`kind ${dish.veg_type}`} role="img" aria-label={KINDS[dish.veg_type]} />{dish.name}</b>
      <span className="grey">{dish.restaurant}</span>
      <span className="ends"><b>{rupees(dish.price)}</b><span className="grey">{dish.rating} ★{away(dish)}</span></span>
    </button>
  );
}

function Restaurant({ place, first, busy, onAsk }) {
  return (
    <button className="card" disabled={busy} onClick={() => onAsk(`Show me the menu of ${place.name}`)}>
      <span className={`pair of-${place.photo_dishes.length}`}>{place.photo_dishes.map((dish) => <Photo first={first} key={dish} dish={dish} />)}</span>
      <b>{place.name}</b>
      <span className="grey">{place.cuisine}</span>
      <span className="ends"><b>{place.rating} ★</b><span className="grey">{away(place)}</span></span>
    </button>
  );
}

// One row that scrolls sideways on a phone. "See all" shows everything we have below each other.
function Row({ title, places, items, children }) {
  const [all, setAll] = useState(false);
  if (!items.length) return null;
  return (
    <section aria-label={title}>
      <div className="row-head">
        <h2>{title}</h2>
        {items.length > 2 && <button className="grey" aria-expanded={all} onClick={() => setAll(!all)}>{all ? "Show less" : "See all"}</button>}
      </div>
      <div className={`row ${places ? "places" : ""} ${all ? "all" : ""}`}>{items.map(children)}</div>
    </section>
  );
}

// home and suggested are null while they load. onAsk sends a normal chat message, so every check stays the same.
export default function Home({ home, suggested, name, hint, problem, nameCard, busy, onAsk, onLocate, locating }) {
  const [first, second] = greeting(name, suggested?.meal);
  const usual = suggested?.usual;
  const best = home?.best_price;
  return (
    <>
      <h1>{first}<br />{second}</h1>
      {hint && <p role="status" className="call-her">{hint}</p>}
      {nameCard}
      {home && !home.located && (
        <p className="locate">Turn on location to see what is near you. <button disabled={Boolean(locating)} onClick={onLocate}>Use my location</button></p>
      )}
      {locating && <p role="status" className="grey">{locating}</p>}
      {problem && <p role="alert">{problem}</p>}
      {!home && !problem && <div className="row loading" aria-label="Loading">{[1, 2, 3, 4].map((i) => <span key={i} className="photo" />)}</div>}
      <div className="offers">
        {best && (
          <button className="offer" disabled={busy} onClick={() => onAsk(`${best.name} from ${best.restaurant}`, best.dish_id)}>
            <span><span className="grey">{home.located ? "Best price nearby" : `Best price in ${home.city}`}</span>
              <strong>{best.name}, {rupees(best.price)}</strong>
              <small>{rupees(best.saving)} under {best.other_restaurant}</small></span>
            <Photo first dish={best.name} />
          </button>
        )}
        {usual?.can_order && (
          <button className="offer usual" disabled={busy} onClick={() => onAsk("My usual, please")}>
            <span><span className="grey">Your usual</span>
              <strong>{usual.name}, {rupees(usual.price * usual.quantity)}</strong>
              <small>{usual.quantity > 1 && `${usual.quantity} pieces, `}{usual.restaurant}, ordered {usual.times_ordered} times</small></span>
            <Photo first dish={usual.name} />
          </button>
        )}
      </div>
      {usual && !usual.can_order && <p className="grey">Your usual {usual.name} is not possible now: {usual.reasons.join(", ")}.</p>}
      {home && (
        <>
          <Row title={titleOf("dishes", home.city, home.dishes_within_km)} items={home.dishes}>
            {(dish, i) => <Dish key={dish.dish_id} first={i < SHOWN} dish={dish} busy={busy} onAsk={onAsk} />}
          </Row>
          <Row places title={titleOf("restaurants", home.city, home.restaurants_within_km)} items={home.restaurants}>
            {(place, i) => <Restaurant key={place.id} first={i < SHOWN} place={place} busy={busy} onAsk={onAsk} />}
          </Row>
          {!home.dishes.length && <p>No open restaurant {home.located ? "within 20 km" : `in ${home.city}`} has a dish for you right now. You can change your food choices in your profile.</p>}
          <p className="note grey">{PHOTO_NOTE}</p>
        </>
      )}
    </>
  );
}
