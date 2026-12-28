"""End-of-session feedback. The LLM writes it; code checks the quotes are real."""
import re

from app import llm, prompts
from app.models import AreaFeedback, Feedback, Session

MIN_STUDENT_TURNS = 2
MIN_QUOTE_WORDS = 2


def _plain(text: str) -> str:
    text = re.sub(r"['’‘`]", "", text.lower())
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())


def quote_is_real(quote: str, student_lines: list[str]) -> bool:
    """True if the student said these words, in this order, within one turn."""
    wanted = _plain(quote)
    if len(wanted.split()) < MIN_QUOTE_WORDS:
        return False
    return any(f" {wanted} " in f" {_plain(line)} " for line in student_lines)


def check_area(area: AreaFeedback, student_lines: list[str]) -> AreaFeedback:
    checked = area.model_copy()
    if checked.quote and not quote_is_real(checked.quote, student_lines):
        checked.quote = ""
    if not checked.enough_evidence:
        checked.strength = checked.quote = ""  # say so rather than invent praise
    return checked


def create_feedback(session: Session) -> Feedback | None:
    """None means the conversation was too short to say anything fair."""
    if len(session.turns) < MIN_STUDENT_TURNS:
        return None
    raw = llm.ask_json(
        prompts.FEEDBACK, prompts.feedback_input(session.turns), Feedback, session.usage, "feedback",
    )
    lines = [turn.student for turn in session.turns]
    return Feedback(**{name: check_area(getattr(raw, name), lines) for name in Feedback.model_fields})
