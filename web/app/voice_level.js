// How the loudness of a voice moves the light and the lemon slice. Everything is between 0 and 1.

// Loudness of sound samples between -1 and 1
export const loudnessOf = (wave) => Math.sqrt(wave.reduce((sum, value) => sum + value * value, 0) / wave.length);

// A normal voice is only about 0.05 to 0.2 loud, so it is made bigger. The light never goes out completely.
export const glow = (loudness) => Math.min(1, 0.16 + loudness * 4.9);

// The size of the 8 pieces of the slice: they move with the level, one after the other. time is in seconds.
export const pieceSizes = (level, time) =>
  Array.from({ length: 8 }, (_, i) => Math.min(1, 0.55 + level * (0.55 + 0.45 * Math.sin(time * 8 + i * 2.1))));

// How far Genie's mouth is open, from 0 to 1. A very quiet sound is a pause, and then it is closed.
export const mouthOpen = (loudness) => Math.min(1, Math.max(0, (loudness - 0.015) * 7));
