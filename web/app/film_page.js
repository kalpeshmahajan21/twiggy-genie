import { useEffect, useRef } from "react";
import { END, filmAt } from "./film";

// Plays the opening film once. This file is only loaded when the film plays, see entrance.js.
export default function FilmPage({ onEnd }) {
  const picture = useRef(null);
  const words = useRef(null);
  useEffect(() => {
    const begin = performance.now();
    let frame = requestAnimationFrame(draw);
    function draw(now) {
      const t = Math.max(0, now - begin) / 1000;
      if (t >= END) return onEnd();
      try {
        const { drawing, viewBox, fit, caption, captionShown } = filmAt(t, picture.current.clientWidth, picture.current.clientHeight);
        picture.current.setAttribute("viewBox", viewBox);
        picture.current.setAttribute("preserveAspectRatio", fit);
        picture.current.innerHTML = drawing; // only our own drawings, no words of a user
        words.current.textContent = caption;
        words.current.style.opacity = captionShown;
        frame = requestAnimationFrame(draw);
      } catch {
        onEnd(); // a broken film never blocks the entrance
      }
    }
    return () => cancelAnimationFrame(frame);
  }, [onEnd]);
  return (
    <div className="film-frame">
      <svg ref={picture} role="img" aria-label="One person with a laptop and one with a phone order food by voice" />
      <p ref={words} className="caption" />
    </div>
  );
}
