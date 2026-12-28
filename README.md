# A conversation with Margaret

A voice role-play for care students. Margaret is a fictional 82-year-old with mild memory loss who does
not want a shower. The student practises communication, consent and dignity. **Success is not that
Margaret has the shower:** accepting her "no" is a good outcome.

Design choices, limits and costs are in [NOTE.md](NOTE.md).

## Set up

You need Python 3.11 or newer (built and tested on 3.12), Google Chrome, and a free
[Gemini API key](https://aistudio.google.com/apikey).

```
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

Put your key after `GEMINI_API_KEY=` in `.env`. That file is ignored by git and must not be shared.

## Run

```
.venv/bin/uvicorn app.main:app --port 8000
```

Open http://localhost:8000 in Chrome and allow the microphone. Hold the button (or Space) to talk, and
release to send. You can also type. Add `?debug=1` to see the trust score, labels and session cost.

Restart the server after changing Python code or `.env`. Sessions are held in memory, so a restart
clears them.

| Setting in `.env` | Meaning |
|---|---|
| `TTS_MODE` | `browser` (default, free) or `gemini` (AI voice, slower, uses quota) |
| `SPEECH_LANG` | Speech recognition language, such as `en-GB` or `en-IN` |
| `CHAT_MODEL`, `TTS_MODEL`, `TTS_VOICE` | Gemini model and voice names |

## Test

```
.venv/bin/pytest                                     # no key or quota needed
.venv/bin/python scripts/run_conversations.py        # four real conversations, about 17 requests
.venv/bin/python scripts/run_conversations.py memory # just one of them
```

The free tier allowed 15 chat requests a minute when this was built, so the script waits and retries
once if it is limited.

## How a turn works

1. Chrome turns speech into text and sends it with the speaking pace and whether Margaret was interrupted.
2. Code checks for clear distress phrases. If it finds one, the role-play stops with no AI call.
3. One Gemini call labels the turn and writes Margaret's reply as JSON, which code validates.
4. Code decides what happens: stop, pause, show a coaching hint, or update trust and reply.

| File | Job |
|---|---|
| `app/main.py` | Routes and turn flow |
| `app/prompts.py` | Margaret's character and the feedback instructions |
| `app/safety.py` | Distress phrases and the fixed safety wording |
| `app/trust.py` | Trust score |
| `app/feedback.py` | Feedback and quote checking |
| `app/llm.py` | The only file that calls Gemini |
| `app/config.py` | Settings and prices |
| `static/` | The page: `app.js` for the flow, `voice.js` for speech |
