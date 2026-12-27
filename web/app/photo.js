import { useEffect, useState } from "react";
import { photoOf, retryAfter } from "./photos";

// The square keeps its size, so nothing jumps. While the photo loads, the square shimmers. A photo that fails is tried again.
// If it never comes, the square stays quiet and empty. The dish name is always written next to it.
// Behind a big photo is the small one, which is mostly there already (loadSmallPhotos).
// small: for rows and small cards. first: it is in view at once, so the browser must not wait for a scroll.
function Picture({ dish, small = false, first = small }) {
  const [tries, setTries] = useState(0);
  const [state, setState] = useState("loading"); // loading, failed (we try again soon), ready or missing

  useEffect(() => {
    if (state !== "failed") return;
    const wait = retryAfter(tries);
    if (wait === null) return setState("missing");
    const timer = setTimeout(() => { setTries(tries + 1); setState("loading"); }, wait);
    return () => clearTimeout(timer);
  }, [state, tries]);

  return (
    <span className={`photo ${state}`} style={small ? undefined : { "--small": `url("${photoOf(dish, { small: true })}")` }}>
      <img src={photoOf(dish, { small, tries })} alt="" loading={first ? "eager" : "lazy"} decoding="async" width={small ? 160 : 400} height={small ? 160 : 400}
        onLoad={() => setState("ready")} onError={() => setState("failed")} />
    </span>
  );
}

// The key makes another dish a new photo. An effect that sets the state back would come too late:
// a photo that the browser already has is loaded before the first effect runs.
export default function Photo(props) {
  return <Picture key={props.dish} {...props} />;
}
