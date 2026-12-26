import { photoOf } from "./photos";

// The square keeps its size, so nothing jumps. A missing photo leaves a mist-coloured square. The dish name is always written next to it.
export default function Photo({ dish }) {
  return (
    <span className="photo">
      <img src={photoOf(dish)} alt="" loading="lazy" decoding="async" width="400" height="400" onError={(event) => { event.target.hidden = true; }} />
    </span>
  );
}
