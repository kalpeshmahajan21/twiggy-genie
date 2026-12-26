// Runs next to the microphone: gives the sound as 16 bit samples in pieces of 100 milliseconds.
const SIZE = 1600;

class Pcm extends AudioWorkletProcessor {
  piece = new Int16Array(SIZE);
  length = 0;

  process([[samples]]) {
    for (const sample of samples ?? []) {
      this.piece[this.length++] = Math.max(-1, Math.min(1, sample)) * 32767;
      if (this.length === SIZE) {
        this.port.postMessage(this.piece.slice().buffer);
        this.length = 0;
      }
    }
    return true;
  }
}

registerProcessor("pcm", Pcm);
