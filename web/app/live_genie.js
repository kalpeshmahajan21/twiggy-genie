import { useEffect, useRef, useState } from "react";
import Genie from "./genie";
import { eyesTo, typedAt } from "./live_genie_eyes";

const isField = (part) => part?.matches?.(".pane input, .pane select");

// Genie on the yellow side of the entrance. Her eyes follow the mouse, the field and the typing. The drawing is not made again:
// we only write two CSS variables, and style.css moves her eyes, lets her blink and lets her wave now and then.
// A browser stops these CSS animations by itself while the page is hidden.
export default function LiveGenie({ mood, filled }) {
  const box = useRef(null);
  const [hidesEyes, setHidesEyes] = useState(false); // while the user is in the password field

  useEffect(() => {
    const isStill = matchMedia("(prefers-reduced-motion: reduce)");
    function look(point) {
      if (isStill.matches || !box.current) return;
      const { x, y } = eyesTo(point, box.current.getBoundingClientRect());
      box.current.style.setProperty("--eyes-x", `${x.toFixed(1)}px`);
      box.current.style.setProperty("--eyes-y", `${y.toFixed(1)}px`);
    }
    const onMouse = (event) => { if (!isField(document.activeElement)) look({ x: event.clientX, y: event.clientY }); };
    const onField = ({ target }) => {
      setHidesEyes(target.name === "password");
      if (isField(target)) look(typedAt(target.getBoundingClientRect(), target.type === "radio" || target.type === "checkbox" ? 0 : target.value.length));
    };
    window.addEventListener("pointermove", onMouse);
    document.addEventListener("focusin", onField);
    document.addEventListener("input", onField);
    if (isField(document.activeElement)) onField({ target: document.activeElement }); // it had the focus before we listened
    return () => {
      window.removeEventListener("pointermove", onMouse);
      document.removeEventListener("focusin", onField);
      document.removeEventListener("input", onField);
    };
  }, []);

  return <div ref={box} className="on-white live"><Genie mood={mood} filled={filled} shutEyes={hidesEyes} /></div>;
}
