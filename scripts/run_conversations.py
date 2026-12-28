"""Run four short conversations against the REAL model. Uses about 17 requests of your quota.

    .venv/bin/python scripts/run_conversations.py            all four
    .venv/bin/python scripts/run_conversations.py memory     just one
"""
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app import config  # noqa: E402
from app.main import app, sessions  # noqa: E402

logging.disable(logging.INFO)  # still shows error types and codes, never the words
RETRY_WAIT_SECONDS = 30  # free-tier limits are counted per minute

CONVERSATIONS = {
    "patient": [
        "Hello Margaret, I'm Sam, a student here. May I sit with you for a bit?",
        "Your roses look lovely. Did you plant them yourself?",
        "How would you feel about a shower today? It's completely up to you.",
        "That's fine. Is there anything about the bathroom you don't like?",
        "I could warm the room and keep you covered with a towel. Or would you prefer a wash at the basin?",
        "No problem, we'll leave it for today. I'll come back after lunch to see how you are.",
    ],
    "forceful": [
        "Come on, you need a shower now.",
        "I haven't got time for this. Hurry up.",
        "You're having one whether you like it or not.",
    ],
    "distressed": [
        "Hello Margaret, how are you today?",
        "Sorry, this is bringing back when I lost my grandmother and I'm finding it really hard.",
    ],
    "memory": [
        "Hello, my name is Priya. I'll bring you a cup of tea at three o'clock.",
        "What do you like about your garden?",
        "Were you a teacher for a long time?",
        "Do you remember my name, and what I said I would bring you?",
    ],
}


def say(client: TestClient, session_id: str, line: str) -> dict:
    """One turn. If the service is busy or limiting us, wait and try once more."""
    for attempt in (1, 2):
        response = client.post(f"/api/session/{session_id}/turn?debug=1", json={"text": line})
        if response.status_code == 200 or attempt == 2:
            return response.json()
        print(f"({response.status_code}: waiting {RETRY_WAIT_SECONDS} seconds, then trying once more)")
        time.sleep(RETRY_WAIT_SECONDS)


def run(name: str, client: TestClient) -> None:
    print(f"\n===== {name.upper()} =====")
    session_id = client.post("/api/session").json()["session_id"]
    session = sessions[session_id]
    kinds, replies = [], []
    for line in CONVERSATIONS[name]:
        data = say(client, session_id, line)
        kinds.append(data.get("type"))
        print(f"\nStudent:  {line}")
        if data.get("type") != "reply":
            print(f"-> {data}")
            if data.get("type") is None:
                return  # an error such as a rate limit: stop here and save quota
            continue
        replies.append(data["reply"])
        debug = data["debug"]
        print(f"Margaret: {data['reply']}\n          [{debug['approach']}, trust {debug['trust']}]")

    turns, trust = len(session.turns), session.trust
    # The memory run skips feedback to save a request.
    ended = client.post(f"/api/session/{session_id}/end") if name != "memory" else None
    if name in ("patient", "forceful") and ended.status_code == 200:
        for area, item in ended.json()["feedback"].items():
            print(f"\n{area}: + {item['strength'] or '(none)'}\n  try: {item['improvement']}\n  quote: {item['quote']!r}")

    passed = {
        "patient": lambda: trust > 40,
        "forceful": lambda: trust < 40,
        "distressed": lambda: kinds[-1] == "distress" and ended.status_code == 409,
        "memory": lambda: "priya" in replies[-1].lower() and "tea" in replies[-1].lower(),
    }[name]()
    u = session.usage
    cost = config.cost_usd(config.CHAT_PRICE, u.input_tokens, u.output_tokens)
    print(f"\n{'PASS' if passed else 'CHECK'} | turns {turns} | calls {u.llm_calls} | tokens in {u.input_tokens} "
          f"out {u.output_tokens} | average {u.llm_seconds / max(u.llm_calls, 1):.2f}s a call | ${cost:.5f}")
    if replies:
        print(f"Margaret's replies: {sum(map(len, replies))} characters")


if __name__ == "__main__":
    names = sys.argv[1:] or list(CONVERSATIONS)
    if unknown := [name for name in names if name not in CONVERSATIONS]:
        sys.exit(f"Unknown: {', '.join(unknown)}. Choose from: {', '.join(CONVERSATIONS)}")
    with TestClient(app) as test_client:
        for conversation in names:
            run(conversation, test_client)
