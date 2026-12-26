import { useEffect, useRef } from "react";
import Genie from "./genie";
import { createWalk } from "./walk";

const SIDE = 0.08; // her drawing has this much empty space on each side, as a share of its width

// The place of a button, or only of the words of a name or a price: its box is as wide as the whole card.
function placeOf(part) {
  if (part.matches("button, a")) return part.getBoundingClientRect();
  const words = document.createRange();
  words.selectNodeContents(part);
  return words.getBoundingClientRect();
}

// Is there nothing of this kind on the page behind her, if she stood at x?
function isFreeOf(kind, button, x) {
  const { width, top, bottom } = button.getBoundingClientRect();
  const page = button.parentElement;
  const begin = page.getBoundingClientRect().left + x;
  const covers = (box) => box.width > 0 && box.right > begin + width * SIDE && box.left < begin + width * (1 - SIDE) && box.bottom > top && box.top < bottom;
  const parts = [...page.querySelectorAll(".view button, .view a, .view b, .view strong")].filter(kind);
  return !parts.some((part) => covers(placeOf(part)));
}

const isPrice = (part) => part.matches("b, strong") && part.textContent.includes("₹");
const isAnything = (part) => !part.querySelector("img"); // of a dish card only the names and prices count, not its photo

// Genie walks along the bottom of the page. A tap starts talking. It writes CSS variables, so React does not draw anything again.
export default function Walker({ mood, disabled, onTalk }) {
  const button = useRef(null);
  const mayWalk = useRef(true);
  mayWalk.current = mood === "hello";

  useEffect(() => {
    const genie = button.current; // React empties button.current before the timer below ends
    const { style, parentElement, offsetWidth } = genie;
    const isFree = (x) => isFreeOf(isAnything, genie, x);
    const isClear = (x) => isFreeOf(isPrice, genie, x);
    const place = (x) => style.setProperty("--x", `${x.toFixed(1)}px`);
    const widest = () => parentElement.clientWidth - offsetWidth;

    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      const timer = setInterval(() => { // she does not walk, she only stands on the first free place
        for (let x = 24; x < widest(); x += 24) if (isFree(x)) return place(x);
      }, 1000);
      return () => clearInterval(timer);
    }

    // Over a button or a price a tap goes through her, so she never takes a tap that was for "Place order".
    const timer = setInterval(() => {
      const x = Number.parseFloat(style.getPropertyValue("--x")) || 0;
      style.pointerEvents = isFree(x) ? "" : "none";
    }, 200);
    const walk = createWalk();
    const begin = performance.now();
    let frame = requestAnimationFrame(draw);
    function draw(now) {
      const { x, step, look } = walk((now - begin) / 1000, widest(), isFree, mayWalk.current, isClear);
      place(x);
      style.setProperty("--step", step.toFixed(2));
      style.setProperty("--look", `${look.toFixed(1)}px`);
      frame = requestAnimationFrame(draw);
    }
    return () => {
      clearInterval(timer);
      cancelAnimationFrame(frame);
    };
  }, []);

  return <button ref={button} className="walker" disabled={disabled} onClick={onTalk} aria-label="Talk to Genie"><Genie mood={mood} /></button>;
}
