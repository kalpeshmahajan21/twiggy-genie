import { Fragment, useEffect, useRef, useState } from "react";
import Genie from "./genie";
import { glow, mouthOpen, pieceSizes } from "./voice_level";
import { greetingShown, labelOf, voiceNote } from "./voice_words";

const MOODS = { off: "hello", listening: "listen", thinking: "think", speaking: "speak" };

// Voice mode: Genie in front of the light, and the user's own last words. On a phone she stands on the text box, and only light is over the page.
// Her words only come with "Show text", and on a phone they are on the Chat page.
// loudness.current is from 0 to 1.
export default function VoiceLight({ on, status, loudness, mine, hers, onTap }) {
  const [showText, setShowText] = useState(false);
  const box = useRef(null);
  const state = on ? status?.state ?? "off" : "off";

  // The light follows the voice slowly, and the mouth follows it at once. 60 times a second, without React.
  useEffect(() => {
    if (!on || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let light = 0;
    let mouth = 0;
    let frame = requestAnimationFrame(draw);
    function draw(milliseconds) {
      const talks = state === "listening" || state === "speaking";
      light += ((talks ? glow(loudness.current) : 0.12) - light) * 0.05;
      mouth += ((state === "speaking" ? mouthOpen(loudness.current) : 0) - mouth) * 0.4;
      const { style } = box.current;
      style.setProperty("--level", light.toFixed(3));
      style.setProperty("--mouth", mouth.toFixed(2));
      pieceSizes(light, milliseconds / 2500).forEach((size, i) => style.setProperty(`--a${i}`, talks ? size.toFixed(3) : 1));
      frame = requestAnimationFrame(draw);
    }
    return () => cancelAnimationFrame(frame);
  }, [on, state]);

  return (
    <div ref={box} className="voice">
      <div className="sea"><i className="light sky" /><i className="light cloud" /><i className="light lemon" /></div>
      {on && (
        <div className={`host ${showText ? "with-text" : ""}`}>
          <button type="button" className="tap" onClick={onTap} disabled={state !== "speaking"} aria-label="Stop Genie and speak"><Genie mood={MOODS[state]} /></button>
          <span className="grey" role="status">{[labelOf(state, status), voiceNote(status)].filter(Boolean).join(". ")}</span>
          <p className="my-words"><span>{mine.split(" ").map((word, i) => <Fragment key={`${i} ${word}`}><i>{word}</i> </Fragment>)}</span></p>
          {greetingShown(status) && <p className="greeting">{greetingShown(status)}</p>}
          {showText && <p className="her-words">{hers}</p>}
          <button type="button" className="show-text" aria-pressed={showText} onClick={() => setShowText(!showText)}>{showText ? "Hide text" : "Show text"}</button>
        </div>
      )}
    </div>
  );
}
