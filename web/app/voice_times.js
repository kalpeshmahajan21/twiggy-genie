// How long one spoken sentence takes, counted from the last word of the user. Only for the console: no words and no names.
export function createTimes({ now = () => performance.now(), show = (times) => console.info("Voice times in milliseconds", JSON.stringify(times)) } = {}) {
  let began = null;
  let times = {};
  return {
    // "end of speech" starts a new sentence, "first sound" ends it.
    mark(name, at = now()) {
      if (name === "end of speech") {
        began = at;
        times = {};
      } else if (began !== null) times[name] ??= Math.round(at - began);
      if (name !== "first sound" || began === null) return;
      show(times);
      began = null;
    },
    server(steps) { if (steps) times.server = steps; },
  };
}
