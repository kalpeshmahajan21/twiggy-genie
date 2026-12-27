import { useEffect, useRef } from "react";
import Genie from "./genie";
import { createWalk, liftOver } from "./walk";

const SIDE = 0.08; // her drawing has this much empty space on each side, as a share of its width

const hasWords = (part) => [...part.childNodes].some((node) => node.nodeType === Node.TEXT_NODE && node.data.trim());
const isPrice = (part) => part.matches("b, strong") && part.textContent.includes("₹");
const isButton = (part) => part.matches("button, a, b, strong") && !part.querySelector("img"); // of a dish card only the name and the price count, not its photo
const isAnything = (part) => hasWords(part) || isButton(part);

// The place of a button, or only of the words of a name or a price: its box is as wide as the whole card.
function placeOf(part) {
  if (part.matches("button, a")) return part.getBoundingClientRect();
  const words = document.createRange();
  words.selectNodeContents(part);
  return words.getBoundingClientRect();
}

// Returns isFree(x, lift): is there nothing of this kind on the page behind her, if she stood there? low: her place above the bottom of the page.
function freeOf(kind, genie, low = 0) {
  const page = genie.parentElement;
  const { left, bottom } = page.getBoundingClientRect();
  const boxes = [...page.querySelectorAll(".view *")].filter(kind).map(placeOf).filter((box) => box.width > 0);
  const { offsetWidth: width, offsetHeight: height } = genie;
  return (x, lift) => {
    const feet = bottom - low - lift;
    const begin = left + x;
    return !boxes.some((box) => box.right > begin + width * SIDE && box.left < begin + width * (1 - SIDE) && box.bottom > feet - height && box.top < feet);
  };
}

// Genie walks along the bottom of the page. On a phone she stands small in the corner, see style.css. A tap starts talking.
// heard: she nods, because she heard "Hey Genie". It writes CSS variables, so React does not draw anything again.
export default function Walker({ mood, heard, disabled, onTalk }) {
  const button = useRef(null);
  const mayWalk = useRef(true);
  mayWalk.current = mood === "hello";

  useEffect(() => {
    const genie = button.current; // React empties button.current before the timers below end
    const { style, parentElement, offsetWidth } = genie;
    // Over a button or a price a tap goes through her, so she never takes a tap that was for "Place order".
    const letThrough = (isTappable) => { style.pointerEvents = isTappable ? "" : "none"; };

    if (!matchMedia("(min-width: 1100px)").matches) { // the same number is in style.css
      const low = Number.parseFloat(getComputedStyle(genie).bottom);
      const timer = setInterval(() => letThrough(freeOf(isButton, genie, low)(genie.offsetLeft, 0)), 200);
      return () => clearInterval(timer);
    }

    let lift = 0; // if the floor is full of names she stands above them, in front of the photos
    let x = 24;
    const place = (next) => { x = next; style.setProperty("--x", `${x.toFixed(1)}px`); };
    const widest = () => parentElement.clientWidth - offsetWidth;
    const isFree = (at) => freeOf(isAnything, genie)(at, lift);
    const isClear = (at) => freeOf(isPrice, genie)(at, lift);
    const chooseLift = () => {
      lift = liftOver(freeOf(isAnything, genie), widest());
      style.setProperty("--lift", `${-lift}px`);
    };
    chooseLift();
    const lifting = setInterval(chooseLift, 500); // the page can scroll or change

    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      const standing = setInterval(() => { // she does not walk, she only stands on the first free place
        const isFreeNow = freeOf(isAnything, genie);
        for (let at = 24; at < widest(); at += 24) if (isFreeNow(at, lift)) return place(at);
      }, 1000);
      return () => { clearInterval(lifting); clearInterval(standing); };
    }

    const tapping = setInterval(() => letThrough(freeOf(isButton, genie)(x, lift)), 200);
    const walk = createWalk();
    const begin = performance.now();
    let frame = requestAnimationFrame(draw);
    function draw(now) {
      const { x: next, step, look } = walk((now - begin) / 1000, widest(), isFree, mayWalk.current, isClear);
      place(next);
      style.setProperty("--step", step.toFixed(2));
      style.setProperty("--look", `${look.toFixed(1)}px`);
      frame = requestAnimationFrame(draw);
    }
    return () => {
      clearInterval(lifting);
      clearInterval(tapping);
      cancelAnimationFrame(frame);
    };
  }, []);

  return <button ref={button} className={`walker ${heard ? "heard" : ""}`} disabled={disabled} onClick={onTalk} aria-label="Talk to Genie"><Genie mood={mood} /></button>;
}
