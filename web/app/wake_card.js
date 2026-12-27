import { useEffect, useState } from "react";
import { Switch } from "./form_fields";
import { forgetNames, learnedNames } from "./learned_names";
import Teach from "./teach";
import { useWakeSwitch } from "./use_wake";

// "Hey Genie" in the profile. The switch in the chat shows the same state. These buttons are no part of the profile form.
export default function WakeCard() {
  const { can, on, turn } = useWakeSwitch();
  const [isTeaching, setIsTeaching] = useState(false);
  const [hasLearned, setHasLearned] = useState(false);
  useEffect(() => setHasLearned(learnedNames().length > 0), [isTeaching]);

  if (!can) return <p>This browser cannot wake her by name. Tap the yellow button and just talk.</p>;
  return (
    <>
      <Switch on={on} onChange={turn}>Wake her with her name</Switch>
      <p>Say hey, hi, hello, yo, look or suno, and then Genie. She listens only while this page is open. Chrome sends this sound to Google to find the words.</p>
      <button type="button" className="wide" onClick={() => setIsTeaching(true)}>Teach her your voice</button>
      {hasLearned && <p>How your “Hey Genie” is written is saved only in this browser. <button type="button" className="link" onClick={() => { forgetNames(); setHasLearned(false); }}>Forget it</button></p>}
      {isTeaching && <Teach isOn={on} onClose={() => setIsTeaching(false)} />}
    </>
  );
}
