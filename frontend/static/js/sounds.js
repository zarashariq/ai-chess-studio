/**
 * Synthesized Web Audio API chess sound effects (zero external audio file dependencies).
 */
window.ChessSounds = (() => {
  let ctx = null;
  let enabled = true;

  function _ctx() {
    if (!enabled) return null;
    if (!ctx && (window.AudioContext || window.webkitAudioContext)) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      ctx = new AudioCtx();
    }
    if (ctx && ctx.state === "suspended") {
      ctx.resume().catch(() => {});
    }
    return ctx;
  }

  function _tone(freq, duration, type = "triangle", gainVal = 0.14, delay = 0) {
    const audio = _ctx();
    if (!audio) return;
    const now = audio.currentTime + delay;
    const osc = audio.createOscillator();
    const gain = audio.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, now);
    gain.gain.setValueAtTime(gainVal, now);
    gain.gain.exponentialRampToValueAtTime(0.001, now + duration);
    osc.connect(gain);
    gain.connect(audio.destination);
    osc.start(now);
    osc.stop(now + duration);
  }

  function playMove() {
    _tone(240, 0.07, "triangle", 0.15);
  }

  function playCapture() {
    _tone(180, 0.08, "sawtooth", 0.14);
    _tone(120, 0.09, "triangle", 0.12, 0.03);
  }

  function playCastle() {
    _tone(260, 0.06, "triangle", 0.14, 0);
    _tone(320, 0.07, "triangle", 0.14, 0.07);
  }

  function playCheck() {
    _tone(520, 0.14, "sine", 0.16);
    _tone(660, 0.12, "triangle", 0.12, 0.04);
  }

  function playGameOver() {
    _tone(440, 0.14, "triangle", 0.14, 0);
    _tone(554, 0.16, "triangle", 0.14, 0.12);
    _tone(659, 0.24, "triangle", 0.14, 0.24);
  }

  function playError() {
    _tone(150, 0.12, "sawtooth", 0.10);
  }

  function setEnabled(val) {
    enabled = Boolean(val);
  }

  function isEnabled() {
    return enabled;
  }

  return {
    playMove,
    playCapture,
    playCastle,
    playCheck,
    playGameOver,
    playError,
    setEnabled,
    isEnabled,
  };
})();
