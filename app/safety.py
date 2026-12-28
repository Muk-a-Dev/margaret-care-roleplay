"""Student distress. Everything the student sees here is written by people, not the LLM."""
import re

PAUSE_TEXT = "Let's pause for a moment. Are you all right to carry on?"

SAFETY_HEADING = "The role-play has stopped"
SAFETY_MESSAGE = [
    "This is not Margaret speaking. The role-play has stopped.",
    "You have done nothing wrong. Conversations like this can bring up strong feelings.",
    "Please speak to your trainer now and let them know how you are.",
    "If you feel unsafe or in immediate danger, contact your local emergency services.",
]

FIRST_HINT = (
    "Start by saying hello, giving your name, and asking if you may join her. "
    "For example: \"Hello Margaret, I'm a student here. May I sit with you for a bit?\""
)

COACHING_HINTS = [
    "Try asking how she feels about it, then leave her time to answer. "
    "For example: \"What would make this more comfortable for you?\"",
    "Offer a real choice, including not now. "
    "For example: \"Would you like to leave it for today, or have a wash at the basin?\"",
    "Show that you heard her before you suggest anything. "
    "For example: \"I understand. It's your decision, and I won't rush you.\"",
]

# Checked before the LLM, so these work even when it is down. Kept narrow and first-person:
# "you seem upset" is about Margaret and must not match. The LLM looks for everything subtler.
# Apostrophes are removed first, so "I'm" is "im" and "can't" is "cant".
_IM = r"\bi(?:m| am)(?: (?!not\b)\w+){0,2} "
_FAMILY = r"(?:nan|nana|nanna|gran|granny|grandma|grandmother|grandad|grandpa|grandfather|mum|mom|mother|dad|father|" \
          r"brother|sister|husband|wife|partner|son|daughter|friend|aunt|auntie|uncle)"
_CLEAR = [
    _IM + r"(?:shaking|trembling)\b(?! (?:your|the|out|this|hands))",
    _IM + r"(?:panicking|hyperventilating|suicidal)\b",
    _IM + r"having (?:a|an) (?:panic|anxiety) attack",
    r"\bim crying\b|\bi am crying\b|\bi cant stop (?:crying|shaking)\b",
    r"\bi (?:cant|cannot|can not) (?:breathe|cope)\b",
    r"\bi (?:cant|cannot|can not) do this any ?more\b",
    r"\bi (?:dont|do not) feel safe\b|\bi feel unsafe\b",
    r"\b(?:i want to|i need to|im going to|i am going to|im gonna|i might|i feel like) (?:die|dying|kill(?:ing)? myself|hurt(?:ing)? myself|harm(?:ing)? myself)\b",
    r"\bremind(?:s|ed|ing)? me of (?:when )?(?:my|losing my) " + _FAMILY + r"(?:s)?\b(?: \w+){0,3} (?:dying|died|death|dead|passing|passed|funeral)\b",
    r"\bremind(?:s|ed|ing)? me of losing my " + _FAMILY + r"\b",
]
_UNSURE = [
    r"\bi (?:cant|cannot|can not) do this\b(?! (?:for|without|if|unless|until|alone|by|with|now|today))",
    r"\bi (?:need|want) to stop\b(?! (?:you|and|by|for))",
    r"\bthis is too much for me\b",
]


def keyword_distress(text: str) -> str:
    """Return none, unsure or clear."""
    plain = re.sub(r"['’‘`]", "", text.lower())
    plain = " ".join(re.sub(r"[^\w\s]", " ", plain).split())
    if any(re.search(pattern, plain) for pattern in _CLEAR):
        return "clear"
    return "unsure" if any(re.search(pattern, plain) for pattern in _UNSURE) else "none"


def more_serious(first: str, second: str) -> str:
    return max(first, second, key=["none", "unsure", "clear"].index)
