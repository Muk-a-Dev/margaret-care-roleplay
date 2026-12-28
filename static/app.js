const $ = (id) => document.getElementById(id);
const debug = new URLSearchParams(location.search).get("debug") === "1";

let config = { tts_mode: "browser", speech_lang: "en-GB" };
let sessionId = null;
let state = "ready"; // ready | listening | thinking | speaking | ending | paused | stopped | done
let round = 0; // goes up at every pause, so late replies from before it are ignored
let interrupted = false;
let listener = null;
let slowTimer = null;

const STATUS = {
  ready: "Your turn",
  listening: "Listening",
  thinking: "Margaret is thinking",
  ending: "Preparing your feedback",
  speaking: "Margaret is speaking",
};

function setState(next) {
  state = next;
  if (["paused", "stopped", "done"].includes(next)) return; // those views have no controls to update
  document.body.dataset.state = next; // the stylesheet moves the status dot from this
  $("status").textContent = STATUS[next];
  clearTimeout(slowTimer);
  if (next === "thinking" || next === "ending") {
    slowTimer = setTimeout(() => { $("status").textContent = "Still working on it. This is slower than usual"; }, 8000);
  }
  const waiting = next === "thinking" || next === "ending";
  $("talk").disabled = !listener || waiting;
  $("send").disabled = $("end").disabled = waiting || next === "listening";
  $("talk").classList.toggle("listening", next === "listening");
  $("talk").textContent = next === "listening" ? "Release to send" : "Hold to talk";
  // A disabled button drops keyboard focus, so give it back when it is the student's turn.
  if ((next === "speaking" || next === "ready") && document.activeElement === document.body) $("talk").focus();
}

function notice(message = "", error = null) {
  $("notice").textContent = message;
  $("restart").hidden = !(error && error.status === 404); // the server no longer knows this session
}

function failure(message, status = 0) {
  return Object.assign(new Error(message), { status });
}

async function post(path, body, timeoutMs = 50000) {
  let response;
  try {
    response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
      signal: AbortSignal.timeout(timeoutMs),
    });
  } catch (error) {
    throw failure(error.name === "TimeoutError"
      ? "That took too long. Please try again."
      : "Cannot reach the server. Check that it is running, then try again.");
  }
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    if (data.detail === "Not Found") throw failure("The server is running an older version. Restart it, then refresh this page.");
    throw failure(typeof data.detail === "string" ? data.detail : "Something went wrong. Please try again.", response.status);
  }
  return response;
}

const postJson = async (path, body) => (await post(path, body)).json();

function addLine(speaker, text) {
  const line = document.createElement("li");
  const name = document.createElement("strong");
  name.textContent = speaker;
  if (speaker === "You") line.className = "you";
  line.append(name, text); // text nodes only, never HTML
  $("transcript").append(line);
  line.scrollIntoView({ block: "nearest" });
  return line;
}

function addHint(text) {
  const line = addLine("Coaching hint", text);
  line.className = "hint";
}

function showView(id) {
  for (const view of document.querySelectorAll("main > section")) view.hidden = view.id !== id;
  document.body.dataset.view = id; // the stylesheet changes the page colour from this
}

// ---------- Pausing and stopping ----------
const sayNeutrally = (text) => speakWithBrowser(text, { voices: NEUTRAL_VOICES, rate: 0.95 });

function silence() {
  round += 1;
  if (listener) listener.cancel();
  stopSpeaking();
}

function showPause() {
  setState("paused");
  silence();
  $("pause-text").textContent = config.pause_text;
  $("pause-status").textContent = "";
  showView("paused");
  $("paused").querySelector("h1").focus();
  sayNeutrally(config.pause_text);
}

function showStopped() {
  setState("stopped");
  silence();
  $("safety-heading").textContent = config.safety_heading;
  $("safety-message").replaceChildren(...config.safety_message.map((text) => {
    const paragraph = document.createElement("p");
    paragraph.textContent = text;
    return paragraph;
  }));
  $("transcript").replaceChildren();
  $("message").value = "";
  showView("stopped");
  $("safety-heading").focus();
  sayNeutrally(config.safety_message.join(" "));
}

// Both show the screen first: help must appear even if the server cannot be reached.
$("help").addEventListener("click", () => {
  showPause();
  postJson(`/api/session/${sessionId}/pause`).catch(() => {});
});

$("stop").addEventListener("click", () => {
  showStopped();
  postJson(`/api/session/${sessionId}/stop`).catch(() => {});
});

$("continue").addEventListener("click", async () => {
  try {
    await postJson(`/api/session/${sessionId}/resume`);
  } catch (error) {
    if (state === "paused") $("pause-status").textContent = error.message;
    return;
  }
  if (state !== "paused") return; // they pressed Stop while we waited
  stopSpeaking();
  interrupted = false;
  notice();
  showView("conversation");
  setState("ready");
  (listener ? $("talk") : $("message")).focus();
});

// ---------- Feedback ----------
const AREAS = { communication: "Communication", consent: "Consent", dignity: "Dignity" };

function element(tag, text, className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

function areaCard(title, area) {
  const card = document.createElement("article");
  card.append(element("h2", title));
  const nothing = area.enough_evidence
    ? "Nothing stood out here this time."
    : "There was not enough in this conversation to say.";
  card.append(element("h3", "What went well"), element("p", area.strength || nothing));
  if (area.quote) card.append(element("h3", "You said"), element("blockquote", area.quote));
  if (area.improvement) card.append(element("h3", "To work on"), element("p", area.improvement));
  if (area.example_phrase) card.append(element("h3", "You could try"), element("p", area.example_phrase, "phrase"));
  return card;
}

function showFeedback(data) {
  setState("done");
  const cards = data.feedback
    ? Object.entries(AREAS).map(([key, title]) => areaCard(title, data.feedback[key]))
    : [element("p", "This conversation was too short to give you fair feedback. Try talking with Margaret for a little longer.")];
  $("feedback-areas").replaceChildren(...cards);
  if (data.debug) {
    $("feedback-debug").hidden = false;
    $("feedback-debug").textContent = JSON.stringify(data.debug, null, 2);
  }
  showView("feedback");
  $("feedback").querySelector("h1").focus();
}

$("end").addEventListener("click", async () => {
  if (state !== "ready" && state !== "speaking") return;
  setState("ending");
  stopSpeaking();
  notice();
  const myRound = round;
  try {
    const data = await postJson(`/api/session/${sessionId}/end${debug ? "?debug=1" : ""}`);
    if (round === myRound && data.type === "feedback") showFeedback(data);
  } catch (error) {
    if (round !== myRound) return;
    notice(error.message, error);
    setState("ready");
  }
});

for (const id of ["again", "restart"]) $(id).addEventListener("click", () => location.reload());

// ---------- Margaret's voice ----------
async function margaretSays(text, turn) {
  const myRound = round;
  let audio = null;
  if (config.tts_mode === "gemini") {
    try {
      audio = await (await post(`/api/session/${sessionId}/tts`, { turn }, 12000)).blob();
    } catch { /* the browser voice below takes over */ }
  }
  addLine("Margaret", text);
  if (round !== myRound) return; // paused while the audio was loading
  setState("speaking");
  if (audio) {
    try { await playAudio(audio); } catch { if (state === "speaking") await speakWithBrowser(text); }
  } else {
    await speakWithBrowser(text);
  }
  if (round === myRound && state === "speaking") setState("ready"); // unless the student has already started talking
}

// ---------- The student's turn ----------
async function sendTurn(text, wpm = null) {
  stopSpeaking();
  notice();
  setState("thinking");
  const line = addLine("You", text);
  $("message").value = ""; // put back below only if the reply fails
  const myRound = round;
  let data;
  try {
    data = await postJson(`/api/session/${sessionId}/turn${debug ? "?debug=1" : ""}`, { text, wpm, interrupted });
  } catch (error) {
    line.remove();
    if (state === "stopped") return;
    $("message").value = text; // keep their words so they can resend
    if (round !== myRound) return;
    notice(error.message, error);
    setState("ready");
    return;
  }
  if (state === "stopped") return;
  if (data.type === "distress") return showStopped(); // even if they have since pressed pause
  if (data.type === "pause" || data.type === "cancelled") {
    line.remove(); // this turn is not part of the scene
    if (round === myRound) showPause();
    return;
  }
  interrupted = false;
  if (data.type === "hint") {
    addHint(data.hint);
    if (round === myRound) {
      setState("ready");
      $("status").textContent = "Your turn. Margaret is waiting, so carry on when you are ready.";
    }
    return;
  }
  if (data.debug) {
    $("debug").hidden = false;
    $("debug").textContent = JSON.stringify({ wpm, ...data.debug }, null, 2);
  }
  await margaretSays(data.reply, data.turn);
}

function startTalking() {
  if (!listener || (state !== "ready" && state !== "speaking")) return;
  interrupted = state === "speaking";
  setState("listening"); // before stopping her voice, so she does not reset the state
  stopSpeaking();
  notice();
  $("message").value = "";
  listener.start();
}

function setUpTalking() {
  listener = createListener({
    lang: config.speech_lang,
    onText: (text) => { $("message").value = text; },
    onDone: ({ text, wpm }) => {
      if (text) return sendTurn(text.slice(0, 1000), wpm);
      notice("I did not catch that. Hold the button while you speak, or type instead.");
      setState("ready");
    },
    onError: (message) => { notice(message); setState("ready"); },
  });
  const talk = $("talk");
  if (!listener) {
    notice("This browser cannot turn speech into text. Use Chrome to talk, or type your messages.");
    return;
  }
  const release = () => { if (state === "listening") listener.stop(); };
  talk.addEventListener("pointerdown", (event) => { if (event.button === 0) { talk.setPointerCapture(event.pointerId); startTalking(); } });
  talk.addEventListener("pointerup", release);
  talk.addEventListener("pointercancel", release);
  talk.addEventListener("contextmenu", (event) => event.preventDefault());
  talk.addEventListener("keydown", (event) => {
    if (event.key !== " " && event.key !== "Enter") return;
    event.preventDefault();
    if (!event.repeat) startTalking();
  });
  talk.addEventListener("keyup", (event) => { if (event.key === " " || event.key === "Enter") release(); });
  talk.addEventListener("blur", release);
  window.addEventListener("blur", release);
}

$("composer").addEventListener("submit", (event) => {
  event.preventDefault();
  const text = $("message").value.trim();
  if (text && (state === "ready" || state === "speaking")) {
    setState("thinking");
    sendTurn(text);
  }
});

// The click also gives the browser permission to play sound.
$("start").addEventListener("click", async () => {
  $("start").disabled = true;
  try {
    const session = await postJson("/api/session");
    config = await (await fetch("/api/config")).json();
    sessionId = session.session_id;
    showView("conversation");
    setUpTalking();
    setState("thinking");
    $("talk").focus();
    await margaretSays(session.opening_line, -1);
  } catch (error) {
    $("intro-status").textContent = error.message;
    $("start").disabled = false;
  }
});
