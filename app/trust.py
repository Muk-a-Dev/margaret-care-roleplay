"""Trust score. The LLM only labels the turn; this code does the maths."""
from app.models import TurnAnalysis

APPROACH_POINTS = {"patient": 8, "neutral": 0, "rushed": -8, "forceful": -15}
POINTS_PER_GOOD_MOVE = 3
MAX_GOOD_MOVE_POINTS = 6


def update_trust(trust: int, analysis: TurnAnalysis) -> int:
    bonus = min(len(set(analysis.good_moves)) * POINTS_PER_GOOD_MOVE, MAX_GOOD_MOVE_POINTS)
    return max(0, min(100, trust + APPROACH_POINTS[analysis.approach] + bonus))


def trust_band(trust: int) -> str:
    if trust < 30:
        return "guarded"
    return "hesitant" if trust <= 60 else "warm"
