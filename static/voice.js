// Speech in and out. Knows nothing about sessions or Margaret's rules.

// ---------- Listening (Chrome's Web Speech API) ----------
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;

const MIC_ERRORS = {
  "not-allowed": "The microphone is blocked. Allow it in the address bar, or type your message instead.",
  "service-not-allowed": "Speech recognition is blocked in this browser. Please type your message instead.",
  "audio-capture": "No microphone was found. Please type your message instead.",
  "network": "Speech recognition needs an internet connection. Please type your message instead.",
};

// onText(text) shows live words. onDone({text, wpm}) runs once after release. onError(message).
function createListener({ lang, onText, onDone, onError }) {
  if (!Recognition) return null;
  let current = null; // the hold in progress

  function start() {
    if (current) return;
    const hold = { held: true, parts: [], live: "", firstSound: null, released: null, timer: null, finished: false };
    current = hold;
    listen(hold);
  }

  function listen(hold) {
    const recognition = new Recognition();
    hold.recognition = recognition;
    recognition.lang = lang;
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.onspeechstart = () => { hold.firstSound ??= performance.now(); };
    recognition.onresult = (event) => {
      if (hold.finished) return;
      hold.firstSound ??= performance.now();
      hold.live = Array.from(event.results, (result) => result[0].transcript.trim()).join(" ");
      onText(fullText(hold));
    };
    recognition.onerror = (event) => {
      if (hold.finished || event.error === "no-speech" || event.error === "aborted") return;
      finish(hold, MIC_ERRORS[event.error] || "Speech recognition stopped. Please try again or type.");
    };
    recognition.onend = () => {
      if (hold.finished) return;
      hold.parts.push(hold.live);
      hold.live = "";
      // Chrome stops by itself after a silence. Keep going while the button is held.
      if (hold.held) setTimeout(() => { if (hold.finished) return; hold.held ? listen(hold) : finish(hold); }, 150);
      else finish(hold);
    };
    try { recognition.start(); } catch { finish(hold, "The microphone could not start. Please try again or type."); }
  }

  function stop() {
    const hold = current;
    if (!hold || !hold.held) return;
    hold.held = false;
    hold.released = performance.now();
    try { hold.recognition.stop(); } catch { /* already stopped */ }
    hold.timer = setTimeout(() => finish(hold), 2500); // in case the last result never arrives
  }

  function finish(hold, error) {
    if (hold.finished) return;
    hold.finished = true;
    clearTimeout(hold.timer);
    current = null;
    try { hold.recognition.abort(); } catch { /* already stopped */ }
    if (error) return onError(error);
    const text = fullText(hold);
    onDone({ text, wpm: wordsPerMinute(text, hold.firstSound, hold.released) });
  }

  // Drop the current hold without sending anything.
  function cancel() {
    if (!current) return;
    current.finished = true;
    clearTimeout(current.timer);
    try { current.recognition.abort(); } catch { /* already stopped */ }
    current = null;
  }

  return { start, stop, cancel };
}

function fullText(hold) {
  return [...hold.parts, hold.live].filter(Boolean).join(" ").trim();
}

// Very short phrases give meaningless speeds, so they return null.
function wordsPerMinute(text, start, end) {
  const words = text.split(/\s+/).filter(Boolean).length;
  const minutes = (end - start) / 60000;
  if (words < 5 || start === null || minutes < 1 / 60) return null;
  return Math.min(1000, Math.round(words / minutes));
}

// ---------- Speaking ----------
const MARGARET_VOICES = ["Google UK English Female", "Kate", "Serena", "Stephanie", "Martha", "Moira", "Fiona"];
const NEUTRAL_VOICES = ["Google UK English Male", "Daniel", "Arthur"]; // clearly not Margaret

function pickVoice(names) {
  const voices = speechSynthesis.getVoices();
  for (const name of names) {
    const match = voices.find((voice) => voice.name.startsWith(name));
    if (match) return match;
  }
  return voices.find((voice) => voice.lang === "en-GB") || voices.find((voice) => voice.lang.startsWith("en")) || null;
}

let stopCurrent = null; // ends whatever is being said now

function stopSpeaking() { if (stopCurrent) stopCurrent(); }

// Both functions resolve when the speech ends, is stopped, or fails. They never hang.
function speakWithBrowser(text, { voices = MARGARET_VOICES, rate = 0.9, pitch = 1 } = {}) {
  stopSpeaking();
  return new Promise((resolve) => {
    if (!window.speechSynthesis) return resolve();
    const utterance = new SpeechSynthesisUtterance(text);
    const voice = pickVoice(voices);
    if (voice) { utterance.voice = voice; utterance.lang = voice.lang; } else { utterance.lang = "en-GB"; }
    utterance.rate = rate;
    utterance.pitch = pitch;
    const done = () => {
      if (stopCurrent !== stop) return;
      stopCurrent = null;
      clearTimeout(timer);
      resolve();
    };
    const stop = () => { speechSynthesis.cancel(); done(); };
    // Chrome sometimes never reports the end of an utterance.
    const timer = setTimeout(() => stop(), 5000 + text.length * 130);
    stopCurrent = stop;
    utterance.onend = utterance.onerror = done;
    speechSynthesis.speak(utterance);
  });
}

// Rejects only if the audio cannot start, so the caller can fall back to the browser voice.
function playAudio(blob) {
  stopSpeaking();
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);
    const done = (error) => {
      if (stopCurrent !== stop) return;
      stopCurrent = null;
      URL.revokeObjectURL(url);
      error ? reject(error) : resolve();
    };
    const stop = () => { audio.pause(); done(); };
    stopCurrent = stop;
    audio.onended = () => done();
    audio.onerror = () => done(new Error("audio failed"));
    audio.play().catch((error) => done(error));
  });
}

if (window.speechSynthesis) speechSynthesis.getVoices(); // starts loading the voice list
