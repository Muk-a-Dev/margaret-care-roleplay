import pytest

from app import llm
from app.feedback import quote_is_real
from tests.conftest import analysis, feedback

LINES = ["I'm Sam. May I sit with you?", "No rush at all"]


@pytest.mark.parametrize("quote", ["May I sit with you?", "may i sit with you", "“I’m Sam.”", "No rush"])
def test_real_quotes_are_kept(quote):
    assert quote_is_real(quote, LINES)


@pytest.mark.parametrize("quote", [
    "How lovely your roses are",
    "with you no rush",    # joins two turns
    "may I sit with yo",   # ends mid-word
    "Sam",                 # too short to mean anything
    "",
])
def test_other_quotes_are_rejected(quote):
    assert not quote_is_real(quote, LINES)


def talk(student, fake_llm, *lines):
    fake_llm.answers += [analysis() for _ in lines]
    for line in lines:
        student.say(line)


def test_invented_quote_is_removed_but_advice_stays(student, fake_llm):
    talk(student, fake_llm, *LINES)
    fake_llm.answers = [feedback(quote="I never said this")]
    consent = student.post("end").json()["feedback"]["consent"]
    assert consent["quote"] == "" and consent["improvement"] == "Wait longer."


def test_margarets_words_are_not_the_students(student, fake_llm):
    talk(student, fake_llm, *LINES)
    fake_llm.answers = [feedback(quote="MARGARET REPLY")]
    assert student.post("end").json()["feedback"]["dignity"]["quote"] == ""


def test_no_praise_without_evidence(student, fake_llm):
    talk(student, fake_llm, *LINES)
    fake_llm.answers = [feedback(enough_evidence=False)]
    assert student.post("end").json()["feedback"]["consent"]["strength"] == ""


def test_short_session_says_so_without_an_llm_call(student, fake_llm):
    talk(student, fake_llm, "Hello")
    assert student.post("end").json() == {"type": "feedback", "feedback": None}
    assert len(fake_llm.prompts) == 1  # only the turn


@pytest.mark.parametrize("stop", [
    lambda student: student.say("I can't do this, I'm shaking"),
    lambda student: (student.post("pause"), student.post("stop")),
])
def test_no_feedback_after_distress_or_stop(student, fake_llm, stop):
    talk(student, fake_llm, *LINES)
    calls = len(fake_llm.prompts)
    stop(student)
    assert student.post("end").status_code == 409
    assert len(fake_llm.prompts) == calls


def test_failed_feedback_can_be_tried_again(student, fake_llm):
    talk(student, fake_llm, *LINES)
    fake_llm.answers = [llm.LLMError(504, "Too slow"), feedback()]
    assert student.post("end").status_code == 504
    assert student.post("end").status_code == 200
