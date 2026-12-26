import { useEffect, useRef } from "react";
import Genie from "./genie";
import { createWalk } from "./walk";

// Genie walks along the bottom of the page. A tap starts talking. It writes CSS variables, so React does not draw anything again.
export default function Walker({ mood, disabled, onTalk }) {
  const button = useRef(null);
  const walks = mood === "hello";

  useEffect(() => {
    if (!walks || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const walk = createWalk();
    const { style, parentElement } = button.current;
    const begin = performance.now();
    let frame = requestAnimationFrame(draw);
    function draw(now) {
      const { x, step, look } = walk((now - begin) / 1000, parentElement.clientWidth - 110);
      style.setProperty("--x", `${x.toFixed(1)}px`);
      style.setProperty("--step", step.toFixed(2));
      style.setProperty("--look", `${look.toFixed(1)}px`);
      frame = requestAnimationFrame(draw);
    }
    return () => cancelAnimationFrame(frame);
  }, [walks]);

  return <button ref={button} className="walker" disabled={disabled} onClick={onTalk} aria-label="Talk to Genie"><Genie mood={mood} /></button>;
}
