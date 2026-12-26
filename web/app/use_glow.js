import { useEffect, useRef } from "react";

const REST = 3000; // after the user scrolled, we leave the page alone for so long

// Moves the glowing card into view. page: the ref of the part that scrolls. dishId: the dish that glows, or null
export function useGlow(page, dishId) {
  const scrolledAt = useRef(-REST);
  useEffect(() => {
    const onScroll = () => { scrolledAt.current = performance.now(); }; // only a person makes these events
    const events = ["wheel", "touchmove", "keydown"];
    events.forEach((name) => window.addEventListener(name, onScroll, { passive: true }));
    return () => events.forEach((name) => window.removeEventListener(name, onScroll));
  }, []);

  useEffect(() => {
    const card = dishId && page.current?.querySelector(".glow");
    if (!card || performance.now() - scrolledAt.current < REST) return;
    const view = page.current.getBoundingClientRect();
    const { top, bottom } = card.getBoundingClientRect();
    const covered = Number.parseFloat(getComputedStyle(page.current).paddingBottom); // by the chat on a phone
    if (top >= view.top && bottom <= view.bottom - covered) return;
    const isStill = matchMedia("(prefers-reduced-motion: reduce)").matches;
    page.current.scrollBy({ top: top - view.top - 20, behavior: isStill ? "auto" : "smooth" });
  }, [dishId]);
}
