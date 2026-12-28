"""Web routes and the turn flow. Run: .venv/bin/uvicorn app.main:app --port 8000"""
import logging

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import config, llm, prompts, safety
from app.feedback import create_feedback
from app.models import Session, SpeechRequest, Turn, TurnAnalysis, TurnRequest
from app.trust import trust_band, update_trust

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
logging.getLogger("httpx2").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)

log = logging.getLogger("margaret")

app = FastAPI(title="Margaret")
sessions: dict[str, Session] = {}  # in memory: a restart clears everything


@app.middleware("http")
async def no_stale_pages(request: Request, call_next):
    """Make the browser check for new page files, so the page always matches the server."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache"
    return response


@app.exception_handler(llm.LLMError)
def llm_error(_: Request, error: llm.LLMError):
    return JSONResponse(status_code=error.status, content={"detail": error.message})


def get_session(session_id: str) -> Session:
    session = sessions.get(session_id)
    if session is None:
        raise HTTPException(404, "This session has expired. Please start a new one.")
    return session


@app.get("/api/config")
def browser_config():
    # The safety wording is sent up front so the page can show it even if the server later fails.
    return {
        "tts_mode": config.TTS_MODE, "speech_lang": config.SPEECH_LANG,
        "pause_text": safety.PAUSE_TEXT,
        "safety_heading": safety.SAFETY_HEADING, "safety_message": safety.SAFETY_MESSAGE,
    }


def log_session(session: Session, how: str) -> float:
    """Totals only, never the words."""
    u = session.usage
    cost = config.cost_usd(config.CHAT_PRICE, u.input_tokens, u.output_tokens) \
        + config.cost_usd(config.tts_price(), u.tts_input_tokens, u.tts_output_tokens)
    log.info(
        "session end=%s turns=%d llm_calls=%d in=%d out=%d llm_seconds=%.1f tts_calls=%d tts_seconds=%.1f cost_usd=%.5f",
        how, len(session.turns), u.llm_calls, u.input_tokens, u.output_tokens, u.llm_seconds,
        u.tts_calls, u.tts_seconds, cost,
    )
    return cost


def stop_for_safety(session: Session) -> dict:
    """Final: no route leads out of this state, so there is no resuming and no feedback."""
    if session.status != "distress":
        log_session(session, "stopped")
    session.status = "distress"
    session.result = None
    session.turns.clear()  # nothing will be assessed, so do not keep the words
    return {"type": "distress"}


def pause_session(session: Session) -> dict:
    session.status = "paused"
    session.pauses += 1
    return {"type": "pause"}


@app.post("/api/session")
def start_session():
    session = Session()
    sessions[session.id] = session
    return {"session_id": session.id, "opening_line": prompts.OPENING_LINE}


@app.post("/api/session/{session_id}/turn")
def take_turn(session_id: str, request: TurnRequest, debug: bool = False):
    session = get_session(session_id)
    if not session.lock.acquire(blocking=False):
        raise HTTPException(409, "Margaret is still thinking. Please wait a moment.")
    try:
        if session.status != "active":
            raise HTTPException(409, "This conversation is not active.")
        by_keyword = safety.keyword_distress(request.text)
        if by_keyword == "clear":
            return stop_for_safety(session)  # no LLM call needed

        pauses_before = session.pauses
        prompt = prompts.turn_input(session.turns, session.trust, request)
        try:
            analysis = llm.ask_json(prompts.PERSONA, prompt, TurnAnalysis, session.usage, "turn")
        except llm.LLMError:
            if by_keyword == "unsure" and session.status == "active":
                return pause_session(session)
            raise

        distress = safety.more_serious(by_keyword, analysis.distress)
        if distress == "clear":
            return stop_for_safety(session)  # Margaret's reply is thrown away
        if session.pauses != pauses_before or session.status != "active":
            return {"type": "cancelled"}  # the student pressed pause while waiting
        if distress == "unsure":
            return pause_session(session)
        if analysis.student_stuck:
            if not session.turns:  # nothing has been said yet, so help them begin
                return {"type": "hint", "hint": safety.FIRST_HINT}
            hint = safety.COACHING_HINTS[session.hints_given % len(safety.COACHING_HINTS)]
            session.hints_given += 1
            return {"type": "hint", "hint": hint}

        # Saved only now, so a failed call changes nothing and can be resent.
        session.trust = update_trust(session.trust, analysis)
        session.turns.append(Turn(request.text, analysis.margaret_reply))
        response = {"type": "reply", "reply": analysis.margaret_reply, "turn": len(session.turns) - 1}
        if debug:
            response["debug"] = {
                "trust": session.trust, "band": trust_band(session.trust),
                **analysis.model_dump(exclude={"margaret_reply"}),
            }
        return response
    finally:
        session.lock.release()


@app.post("/api/session/{session_id}/pause")
def pause(session_id: str):
    session = get_session(session_id)
    if session.status != "active":
        return {"type": "distress" if session.status == "distress" else "pause"}
    return pause_session(session)


@app.post("/api/session/{session_id}/resume")
def resume(session_id: str):
    session = get_session(session_id)
    if session.status not in ("paused", "active"):
        raise HTTPException(409, "This role-play has stopped and cannot be resumed.")
    session.status = "active"
    return {"type": "active"}


@app.post("/api/session/{session_id}/stop")
def stop(session_id: str):
    return stop_for_safety(get_session(session_id))


@app.post("/api/session/{session_id}/end")
def end_session(session_id: str, debug: bool = False):
    session = get_session(session_id)
    if not session.lock.acquire(blocking=False):
        raise HTTPException(409, "Margaret is still thinking. Please wait a moment.")
    try:
        if session.status == "ended":
            return session.result
        if session.status != "active":  # above all, never after distress
            raise HTTPException(409, "There is no feedback for this session.")
        pauses_before = session.pauses
        feedback = create_feedback(session)  # if this fails the session stays open to try again
        if session.pauses != pauses_before or session.status != "active":
            return {"type": "cancelled"}  # the student pressed pause while waiting
        session.status = "ended"
        session.result = {"type": "feedback", "feedback": feedback.model_dump() if feedback else None}
        cost = log_session(session, "feedback")
        if debug:
            session.result["debug"] = {"cost_usd": round(cost, 5), "usage": vars(session.usage)}
        return session.result
    finally:
        session.lock.release()


@app.post("/api/session/{session_id}/tts")
def speech(session_id: str, request: SpeechRequest):
    """Takes a turn number, not text, so nobody can use this as a free voice service."""
    session = get_session(session_id)
    if config.TTS_MODE != "gemini":
        raise HTTPException(409, "Server voice is switched off.")
    if session.status != "active" or request.turn >= len(session.turns):
        raise HTTPException(409, "There is nothing to say.")
    text = prompts.OPENING_LINE if request.turn == -1 else session.turns[request.turn].margaret
    return Response(llm.speak(text, session.usage), media_type="audio/wav")


@app.get("/")
def index():
    return FileResponse(config.ROOT / "static" / "index.html")


app.mount("/static", StaticFiles(directory=config.ROOT / "static"), name="static")
