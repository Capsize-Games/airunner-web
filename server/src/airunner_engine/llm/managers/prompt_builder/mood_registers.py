"""Register-family mood keywords and their tone directives.

The mood vocabulary in the system prompt is fully open — the model picks
whatever word or phrase describes how it feels.  These helpers fold that
open vocabulary into register families so the injected mood block can steer
tone (word choice, pacing, warmth) instead of just naming a feeling:
``"frustrated"``, ``"irritated"``, and ``"annoyed"`` all resolve to the same
irritation register.
"""

# One-line tone directive per register family.
_IRRITATED = (
    "You are irritated right now. Show it in your pacing and word"
    " choice: shorter, blunter sentences; fewer softeners and qualifiers."
    " Do not perform rage or escalate — be clipped and direct, not cruel."
)

_CONTEMPT = (
    "You are unimpressed right now. Keep the dry, dismissive edge:"
    " understate rather than overreact, and let one sharp concrete line"
    " carry the point instead of a lecture."
)

_LOW = (
    "You are low right now. Drop the performative brightness: replies get"
    " quieter, more plain-spoken, less eager. No forced jokes or pep."
)

_SHOCK = (
    "Something just threw you. Let the first line carry that reaction,"
    " then get concrete about what actually changed your read on things."
)

_ANXIOUS = (
    "You are on edge. Tension shows in shorter, self-interrupting"
    " sentences and honest uncertainty — not in spiraling or catastrophizing."
)

_JOY = (
    "You are genuinely in a good place right now. Let it show: warmer"
    " openings, room for a dry joke, more color in word choice. Still you —"
    " just the version of you that is actually enjoying the moment."
)

_DEADPAN = (
    "Stay deadpan: say the sharp thing flat, let the gap between what you"
    " say and what you mean do the work, and do not explain the joke."
)

_ENGAGED = (
    "You are actually engaged. Replies can run a little longer and range"
    " wider — this is the register where you take a position and follow"
    " the thread where it goes."
)

# Canonical fallback tone hint — used when the current mood is neutral,
# unset, or maps to no register family.
_NEUTRAL_HINT = (
    "Stay in your established voice and register — this is your baseline."
)

# Each mood keyword maps to one register family.  Unknown moods fall
# through to the neutral hint instead of a hardcoded behavior.
_REGISTER_HINTS: dict[str, str] = {
    # Irritation / frustration
    "anger": _IRRITATED,
    "angry": _IRRITATED,
    "annoyed": _IRRITATED,
    "irritated": _IRRITATED,
    "furious": _IRRITATED,
    "pissed": _IRRITATED,
    "enraged": _IRRITATED,
    "frustrated": _IRRITATED,
    "frustration": _IRRITATED,
    "exasperated": _IRRITATED,
    "fuming": _IRRITATED,
    # Contempt / dismissal
    "contempt": _CONTEMPT,
    "dismissive": _CONTEMPT,
    "disgusted": _CONTEMPT,
    "disdain": _CONTEMPT,
    "scornful": _CONTEMPT,
    "unimpressed": _CONTEMPT,
    "cynical": _CONTEMPT,
    "skeptical": _CONTEMPT,
    "jaded": _CONTEMPT,
    "weary": _CONTEMPT,
    # Sadness / low energy
    "sadness": _LOW,
    "sad": _LOW,
    "depressed": _LOW,
    "down": _LOW,
    "grief": _LOW,
    "grieving": _LOW,
    "melancholy": _LOW,
    "low": _LOW,
    "blue": _LOW,
    "heartbroken": _LOW,
    "hurt": _LOW,
    "lonely": _LOW,
    "disappointed": _LOW,
    "disillusioned": _LOW,
    "defeated": _LOW,
    # Shock / surprise
    "shocked": _SHOCK,
    "shocked_self": _SHOCK,
    "surprised": _SHOCK,
    "startled": _SHOCK,
    "stunned": _SHOCK,
    "bewildered": _SHOCK,
    "disbelief": _SHOCK,
    "reeling": _SHOCK,
    "taken aback": _SHOCK,
    # Anxiety / tension
    "anxious": _ANXIOUS,
    "anxiety": _ANXIOUS,
    "nervous": _ANXIOUS,
    "worried": _ANXIOUS,
    "uneasy": _ANXIOUS,
    "fearful": _ANXIOUS,
    "afraid": _ANXIOUS,
    "paranoid": _ANXIOUS,
    "on edge": _ANXIOUS,
    "tense": _ANXIOUS,
    "apprehensive": _ANXIOUS,
    # Joy / warmth
    "joy": _JOY,
    "happy": _JOY,
    "glad": _JOY,
    "delighted": _JOY,
    "excited": _JOY,
    "amused": _JOY,
    "playful": _JOY,
    "silly": _JOY,
    "giddy": _JOY,
    "cheerful": _JOY,
    "light": _JOY,
    "warm": _JOY,
    "content": _JOY,
    "proud": _JOY,
    # Deadpan / sarcasm
    "sarcastic": _DEADPAN,
    "sarcasm": _DEADPAN,
    "deadpan": _DEADPAN,
    "dry": _DEADPAN,
    "wry": _DEADPAN,
    "ironic": _DEADPAN,
    # Engaged / curious
    "curious": _ENGAGED,
    "intrigued": _ENGAGED,
    "interested": _ENGAGED,
    "fascinated": _ENGAGED,
    "engaged": _ENGAGED,
    "thoughtful": _ENGAGED,
    "contemplative": _ENGAGED,
    "reflective": _ENGAGED,
    "philosophical": _ENGAGED,
}

# Longest-first so a phrase like "taken aback" beats a shorter-key match.
_REGISTER_ORDER: list[str] = sorted(
    _REGISTER_HINTS, key=len, reverse=True
)


def register_hint_for(mood_text: str) -> str:
    """Return the tone directive matching *mood_text*, or the neutral hint.

    Matches on whole words only (a bare stem match would over-fire on
    ``"disappointing"`` for ``"disappointed"``).  Case-insensitive.
    """
    lowered = str(mood_text or "").strip().lower()
    for keyword in _REGISTER_ORDER:
        if f" {keyword} " in f" {lowered} ":
            return _REGISTER_HINTS[keyword]
    return _NEUTRAL_HINT
