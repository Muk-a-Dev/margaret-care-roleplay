"""Shared helpers. No test ever calls Gemini."""
import pytest
from fastapi.testclient import TestClient

from app import llm
from app.main import app, sessions
from app.models import AreaFeedback, Feedback, TurnAnalysis


def analysis(**changes) -> TurnAnalysis:
    base = dict(distress="none", student_stuck=False, approach="neutral",
                good_moves=[], concerns=[], margaret_reply="MARGARET REPLY")
    return TurnAnalysis(**{**base, **changes})


def feedback(**changes) -> Feedback:
    base = dict(enough_evidence=True, strength="You asked first.", improvement="Wait longer.",
                example_phrase="Take your time.", quote="")
    area = AreaFeedback(**{**base, **changes})
    return Feedback(communication=area, consent=area, dignity=area)


class FakeLLM:
    """Returns queued answers in order; an exception in the queue is raised."""

    def __init__(self):
        self.answers, self.prompts = [], []

    def __call__(self, system, prompt, schema, usage, label):
        self.prompts.append(prompt)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture
def fake_llm(monkeypatch):
    fake = FakeLLM()
    monkeypatch.setattr(llm, "ask_json", fake)
    return fake


class Student:
    """A small client for one session."""

    def __init__(self):
        self.http = TestClient(app)
        self.id = self.http.post("/api/session").json()["session_id"]

    @property
    def session(self):
        return sessions[self.id]

    def post(self, action, **body):
        return self.http.post(f"/api/session/{self.id}/{action}", json=body)

    def say(self, text):
        return self.post("turn", text=text)


@pytest.fixture
def student(fake_llm):
    return Student()
