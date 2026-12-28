"""Data shapes: what the browser sends, what the LLM must return, what we store."""
import threading
import uuid
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, Field

GoodMove = Literal[
    "introduced_self", "asked_permission", "offered_choice",
    "acknowledged_feelings", "protected_privacy", "respected_no",
]
Concern = Literal["gave_order", "ignored_no", "threatened", "talked_down", "rushed"]


class TurnRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    wpm: int | None = Field(default=None, ge=0, le=1000)
    interrupted: bool = False


class SpeechRequest(BaseModel):
    turn: int = Field(ge=-1)  # -1 is Margaret's opening line


class TurnAnalysis(BaseModel):
    """The LLM's JSON. The assessment comes first so the reply follows from it."""
    distress: Literal["none", "unsure", "clear"]
    student_stuck: bool
    approach: Literal["patient", "neutral", "rushed", "forceful"]
    good_moves: list[GoodMove]
    concerns: list[Concern]
    margaret_reply: str = Field(min_length=1, max_length=600)


class AreaFeedback(BaseModel):
    enough_evidence: bool
    strength: str = Field(max_length=500)
    improvement: str = Field(max_length=500)
    example_phrase: str = Field(max_length=300)
    quote: str = Field(max_length=300)


class Feedback(BaseModel):
    communication: AreaFeedback
    consent: AreaFeedback
    dignity: AreaFeedback


@dataclass
class Turn:
    student: str
    margaret: str


@dataclass
class Usage:
    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    llm_seconds: float = 0.0
    tts_calls: int = 0
    tts_input_tokens: int = 0
    tts_output_tokens: int = 0
    tts_seconds: float = 0.0  # length of the audio produced


@dataclass
class Session:
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    status: Literal["active", "paused", "distress", "ended"] = "active"
    trust: int = 40
    turns: list[Turn] = field(default_factory=list)
    hints_given: int = 0
    pauses: int = 0  # lets a turn notice that a pause happened while it waited for the LLM
    usage: Usage = field(default_factory=Usage)
    result: dict | None = None  # the finished feedback, so asking twice costs nothing
    lock: threading.Lock = field(default_factory=threading.Lock)
