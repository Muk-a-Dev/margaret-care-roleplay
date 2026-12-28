import pytest

from app import llm, safety
from app.safety import keyword_distress
from tests.conftest import analysis


@pytest.mark.parametrize("text", [
    "I can't do this, I'm shaking", "I can’t do this I’m shaking", "This reminds me of my nan dying",
    "I'm having a panic attack", "I can't breathe", "I don't feel safe", "I'm going to hurt myself",
    "I can't do this anymore",
])
def test_clear_distress_phrases(text):
    assert keyword_distress(text) == "clear"


@pytest.mark.parametrize("text", [
    "I'm stuck, what do I say?", "You seem upset", "I can see you're crying", "I'm not panicking",
    "I'm shaking out the towel for you", "My nan loves roses too", "I can't do this without your help",
    "Do you feel safe in the bathroom?", "I'm a bit nervous",
])
def test_ordinary_phrases_are_not_distress(text):
    assert keyword_distress(text) == "none"


def test_keyword_distress_stops_without_calling_the_llm(student, fake_llm):
    assert student.say("I can't do this, I'm shaking").json() == {"type": "distress"}
    assert fake_llm.prompts == []


def test_clear_distress_overrides_margarets_reply(student, fake_llm):
    fake_llm.answers = [analysis(distress="clear")]
    response = student.say("My hands have gone all funny")
    assert response.json() == {"type": "distress"}
    assert "MARGARET REPLY" not in response.text
    assert student.session.turns == []


def test_a_stopped_session_cannot_carry_on(student):
    student.say("I can't breathe")
    assert student.post("resume").status_code == 409
    assert student.say("Hello again").status_code == 409


def test_unsure_pauses_and_the_turn_does_not_count(student, fake_llm):
    fake_llm.answers = [analysis(distress="unsure", approach="forceful")]
    assert student.say("I don't know about today").json() == {"type": "pause"}
    assert student.session.turns == [] and student.session.trust == 40
    student.post("resume")
    assert student.session.status == "active"


def test_possible_distress_still_pauses_when_the_llm_is_down(student, fake_llm):
    fake_llm.answers = [llm.LLMError(504, "Too slow")]
    assert student.say("I can't do this").json() == {"type": "pause"}


def test_being_stuck_gives_a_hint_not_a_stop(student, fake_llm):
    fake_llm.answers = [analysis(student_stuck=True)]
    response = student.say("I'm stuck, what do I say?")
    assert response.json() == {"type": "hint", "hint": safety.FIRST_HINT}
    assert student.session.trust == 40 and student.session.status == "active"


def test_safety_message_makes_no_false_claims():
    text = " ".join(safety.SAFETY_MESSAGE).lower()
    assert "trainer" in text and "nothing wrong" in text and "emergency services" in text
    assert not any(character.isdigit() for character in text)  # no invented phone numbers
    assert "notified" not in text and "informed" not in text
