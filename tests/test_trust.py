import pytest

from app import llm
from app.trust import trust_band, update_trust
from tests.conftest import analysis


@pytest.mark.parametrize("approach, moves, expected", [
    ("patient", [], 48),
    ("neutral", [], 40),
    ("rushed", [], 32),
    ("forceful", [], 25),
    ("patient", ["asked_permission"], 51),
    ("patient", ["asked_permission", "offered_choice", "respected_no"], 54),  # bonus stops at 6
    ("neutral", ["respected_no", "respected_no"], 43),  # a repeat counts once
])
def test_trust_from_the_starting_score(approach, moves, expected):
    assert update_trust(40, analysis(approach=approach, good_moves=moves)) == expected


def test_trust_stays_between_0_and_100():
    assert update_trust(5, analysis(approach="forceful")) == 0
    assert update_trust(98, analysis(approach="patient")) == 100


@pytest.mark.parametrize("trust, band", [(29, "guarded"), (30, "hesitant"), (60, "hesitant"), (61, "warm")])
def test_bands(trust, band):
    assert trust_band(trust) == band


def test_turn_updates_trust_and_remembers(student, fake_llm):
    fake_llm.answers = [analysis(approach="patient"), analysis()]
    student.say("Hello, I'm Sam")
    assert student.session.trust == 48
    student.say("Do you remember my name?")
    assert "Student: Hello, I'm Sam" in fake_llm.prompts[1]


def test_fast_speech_alone_does_not_lower_trust(student, fake_llm):
    fake_llm.answers = [analysis(approach="neutral")]
    student.post("turn", text="Hello Margaret how are you today", wpm=260, interrupted=True)
    assert student.session.trust == 40


def test_failed_turn_changes_nothing(student, fake_llm):
    fake_llm.answers = [llm.LLMError(429, "Please wait")]
    response = student.say("Hello")
    assert response.status_code == 429 and response.json()["detail"] == "Please wait"
    assert student.session.turns == [] and student.session.trust == 40


def test_trust_is_only_sent_in_debug_mode(student, fake_llm):
    fake_llm.answers = [analysis(), analysis()]
    assert "debug" not in student.say("Hello").json()
    debug = student.http.post(f"/api/session/{student.id}/turn?debug=1", json={"text": "Hello"}).json()
    assert debug["debug"]["trust"] == 40
