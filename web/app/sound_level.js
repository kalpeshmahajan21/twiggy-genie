// Our voice sends some parts of an answer louder than others. Before a part plays, it is brought to the same loudness.
const WANTED = 0.15; // how loud speech is, on average (0 to 1)
const HIGHEST = 0.95; // above 1 the sound would be cut, and that is what distortion is
const PIECE = 0.02; // seconds
const FADE = 0.01; // seconds at both ends, so nothing clicks

// Changes the samples (-1 to 1) themselves. rate: samples in a second.
export function evenOut(samples, rate) {
  const size = Math.round(PIECE * rate);
  const pieces = [];
  let highest = 0;
  for (let from = 0; from < samples.length; from += size) {
    const piece = samples.subarray(from, from + size);
    let sum = 0;
    for (const one of piece) {
      sum += one * one;
      highest = Math.max(highest, Math.abs(one));
    }
    pieces.push(sum / piece.length);
  }
  if (!highest) return;
  const loudest = Math.max(...pieces);
  const speech = pieces.filter((one) => one > loudest / 100); // without the pauses, so a pause makes nothing louder
  const loudness = Math.sqrt(speech.reduce((sum, one) => sum + one, 0) / speech.length);
  const gain = Math.min(WANTED / loudness, HIGHEST / highest);
  const fade = Math.min(Math.round(FADE * rate), samples.length / 2);
  for (let i = 0; i < samples.length; i++) samples[i] *= gain * Math.min(1, i / fade, (samples.length - 1 - i) / fade);
}
