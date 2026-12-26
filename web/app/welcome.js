import { useEffect } from "react";
import Genie from "./genie";
import { FoodPattern } from "./line_drawings";

const SECONDS = 2.5;

// "Welcome, Kalpesh." over the home page, which loads behind it. A tap or a key ends it.
export default function Welcome({ name, onEnd }) {
  useEffect(() => {
    const timer = setTimeout(onEnd, SECONDS * 1000);
    return () => clearTimeout(timer);
  }, [onEnd]);
  return (
    <button className="welcome" onClick={onEnd} autoFocus>
      <FoodPattern width={1900} height={1000} seed={5} />
      <span className="hi" role="status"><b>{name ? `Welcome, ${name}.` : "Welcome."}</b><span>Genie is ready. What are you craving?</span></span>
      <span className="on-white"><Genie mood="done" /></span>
    </button>
  );
}
