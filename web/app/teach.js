import { useEffect, useRef, useState } from "react";
import { at, genie, INK, LEMON, slice, soundWave } from "./film_drawings";
import { mayBeName, saveNames } from "./learned_names";
import { createTeacher } from "./teacher";
import { afterWakeWords } from "./wake";

const TIMES = 3;
const FLOOR = 246;
const FULL = Array(8).fill(1);

function pictureAt(time, isDone) {
  const sizes = isDone ? FULL : FULL.map((_, i) => 0.55 + 0.45 * Math.abs(Math.sin(time * 6 + i * 1.3)));
  return [
    `<path d="M0,${FLOOR}H560" stroke="${INK}" stroke-width="3.5"/>`,
    isDone ? "" : soundWave(70, 150, 190, 150, time, 7) + soundWave(490, 150, 370, 150, time + 0.4, 7),
    at(280, FLOOR, 0.74, genie(isDone ? { arms: "up", eyes: "joy", mouth: "open", sizes } : { arms: "ear", eyes: "side", sizes })),
  ].join("");
}

// The user says "Hey Genie" three times, and we keep how the browser writes it.
export default function Teach({ isOn, onClose }) {
  const box = useRef(null);
  const picture = useRef(null);
  const teacher = useRef(null);
  const [names, setNames] = useState([]);
  const [line, setLine] = useState("Listening");
  const isDone = names.length >= TIMES;

  useEffect(() => {
    const dialog = box.current;
    dialog.showModal();
    teacher.current = createTeacher({
      Recognition: window.SpeechRecognition || window.webkitSpeechRecognition,
      onName(text) {
        const isKnown = afterWakeWords(text) === "";
        if (!isKnown && !mayBeName(text)) return setLine("Please say only “Hey Genie”.");
        setNames((old) => [...old, text]);
      },
      onQuiet: () => setLine("I did not hear you. Come a little closer."),
      onProblem: () => setLine("The microphone is blocked. Allow it in the browser and try again."),
    });
    teacher.current.start();
    return () => {
      teacher.current.stop();
      dialog.close();
    };
  }, []);

  useEffect(() => {
    if (names.length && !isDone) setLine(`Got it. ${TIMES - names.length} more.`);
    if (!isDone) return;
    teacher.current.stop();
    saveNames(names);
  }, [names]);

  useEffect(() => {
    const draw = (now) => { picture.current.innerHTML = pictureAt(now / 1000, isDone); }; // only our own drawings
    draw(2000);
    if (isDone || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const timer = setInterval(() => draw(performance.now()), 50);
    return () => clearInterval(timer);
  }, [isDone]);

  return (
    <dialog ref={box} className="invitation teach" aria-labelledby="teach-title" onCancel={onClose}>
      <svg ref={picture} viewBox="0 0 560 270" aria-hidden="true" />
      <div>
        <h2 id="teach-title">{isDone ? "She knows how you say it now." : "Say “Hey Genie”."}</h2>
        <p>{!isDone ? "Three times, the way you always say it." : isOn ? "Try it any time: “Hey Genie, one masala dosa.”" : "Switch “Hey Genie” on, and try: “Hey Genie, one masala dosa.”"}</p>
        <div className="slices" role="img" aria-label={`${Math.min(names.length, TIMES)} of ${TIMES}`}>
          {[0, 1, 2].map((i) => (i < names.length
            ? <svg key={i} viewBox="-52 -52 104 104" dangerouslySetInnerHTML={{ __html: slice(50, FULL) }} />
            : <svg key={i} viewBox="-52 -52 104 104"><circle r="48" fill="none" stroke="#a9adb3" strokeWidth="5" strokeDasharray="9 9" /></svg>))}
        </div>
        {!isDone && <p className="state" role="status">{line}</p>}
        <button type="button" className={isDone ? "wide lemon" : "wide"} autoFocus onClick={onClose}>{isDone ? "Done" : "Stop"}</button>
      </div>
    </dialog>
  );
}
