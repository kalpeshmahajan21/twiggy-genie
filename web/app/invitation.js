import { useEffect, useRef } from "react";
import { invitationText, inviteAt, markInvited, neverInvite } from "./invitation_film";

const STILL = 3.8; // the second of the still picture: she is awake

// One window, once a day: "Hey Genie" exists. <dialog> keeps the focus inside, gives it back afterwards, and closes with Escape.
export default function Invitation({ can, onTry, onClose }) {
  const box = useRef(null);
  const picture = useRef(null);
  const { title, text, small } = invitationText(can);

  useEffect(() => {
    markInvited(can);
    const dialog = box.current;
    dialog.showModal();
    let frame;
    const draw = (seconds) => { picture.current.innerHTML = inviteAt(seconds); }; // only our own drawings
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) draw(STILL);
    else frame = requestAnimationFrame(function play(now) {
      draw(Math.max(0, now / 1000 - begin));
      frame = requestAnimationFrame(play);
    });
    const begin = performance.now() / 1000;
    return () => {
      cancelAnimationFrame(frame);
      dialog.close();
    };
  }, []);

  return (
    <dialog ref={box} className="invitation" aria-labelledby="invitation-title" onCancel={onClose}>
      <svg ref={picture} viewBox="0 0 560 300" aria-hidden="true" />
      <div>
        <h2 id="invitation-title">{title}</h2>
        <p>{text}</p>
        <div className="two"><button className="wide lemon" autoFocus onClick={onTry}>Try it now</button><button className="wide" onClick={onClose}>Maybe later</button></div>
        <small>{small}</small>
        <button className="link" onClick={() => { neverInvite(); onClose(); }}>Do not ask again</button>
      </div>
    </dialog>
  );
}
