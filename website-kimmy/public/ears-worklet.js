// Runs in the browser's audio thread: hands the microphone's sound to ears.js in small pieces.
registerProcessor("kimmy-ears", class extends AudioWorkletProcessor {
  constructor() { super(); this.buf = new Float32Array(2048); this.n = 0; }
  process(inputs) {
    const c = inputs[0][0];
    if (c) for (let i = 0; i < c.length; i++) {
      this.buf[this.n++] = c[i];
      if (this.n === this.buf.length) { this.port.postMessage(this.buf.slice(0)); this.n = 0; }
    }
    return true;
  }
});
