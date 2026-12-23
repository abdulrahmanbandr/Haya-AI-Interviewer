"""Spots when the candidate wants to stop, in code, so ending never depends on the LLM.

Two checks on what the candidate said:
  wants_to_end(text)     the turn ends with a goodbye or a request to stop
  is_only_goodbye(text)  the turn is nothing but that, so it is not an answer to grade
"""

import re

import goodbye_ar

_FILLER = (r"(?:ok|okay|so|well|um|uh|alright|all right|right|yeah|yes|no|and|then|now|for now|please|sorry|hi|hey|haya|"
           r"everyone|sir|thanks|thank you|thank you so much|thank you very much|thanks a lot|"
           r"for your time|for the interview|have a (?:nice|good|great) (?:day|one|night|evening))")
_FAREWELL = r"(?:good ?bye?s?|bye(?: bye)*|see you(?: later| soon| next time)?|see ya|talk to you later)"
_WANT = r"(?:i (?:want|would like|need|have|wanna|gotta|got)(?: to)?|i d like to|i m going to|let s|let us|let me|can we|could we|can you|please|we can)"
_THING = r"(?:(?:the|this|our) )?(?:interview|call|session|conversation)"
_STOP = (rf"(?:{_WANT} (?:just )?(?:end|stop|finish|quit|leave)(?: {_THING}| it)?(?: here| now| there)?"
         rf"|(?:end|stop|finish|quit) {_THING}(?: here| now)?|stop here"
         rf"|{_WANT} say {_FAREWELL}"
         r"|i (?:have to|need to|must|gotta|got to|have got to) (?:go|leave))")
_END = rf"(?:{_FAREWELL}|{_STOP})"

_ONLY = re.compile(rf"(?:{_FILLER} )*{_END}(?: (?:{_FILLER}|{_END}))*")
_AT_END = re.compile(rf"(?:^|.* ){_END}(?: {_FILLER})*")
# "We had to say goodbye to the old system", "it prints goodbye": talking about it, not leaving.
_MENTION = re.compile(r"\b(?:say|says|said|saying|print|prints|printed|printing|return|returns|wave|waved|a|the|word|message) "
                      rf"{_FAREWELL}(?: {_FILLER})*$")
_WANTS_TO_SAY = re.compile(rf"{_WANT} say {_FAREWELL}(?: {_FILLER})*$")

_NOT_YET = re.compile(r"\b(?:don t|do not|didn t|did not) (?:want|need|have|wanna)\b[a-z0-9 ]*$")


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def is_only_goodbye(text: str) -> bool:
    if goodbye_ar.has_arabic(text):
        return goodbye_ar.is_only_goodbye(text)
    return bool(_ONLY.fullmatch(_norm(text)))


_HELLO = re.compile(r"(?:(?:hello|hi|hey|haya|there|ok|okay|yes|yeah|um|uh|so|ready|i m ready|can you hear me|"
                    r"are you there|is anyone there|is it working|is this working|start|let s start|let s go|"
                    r"good (?:morning|afternoon|evening)|sorry|what|test|testing|one two three) ?)+")


def is_only_hello(text: str) -> bool:
    """"Hello? Can you hear me?": the candidate is checking the call, not introducing themselves."""
    if goodbye_ar.has_arabic(text):
        return goodbye_ar.is_only_hello(text)
    return bool(_HELLO.fullmatch(_norm(text)))


def wants_to_end(text: str) -> bool:
    if goodbye_ar.has_arabic(text):
        return goodbye_ar.wants_to_end(text)
    t = _norm(text)
    if _ONLY.fullmatch(t):
        return True
    # "...and that was the project. Goodbye." The last sentence alone is a goodbye.
    sentences = [s for s in re.split(r"[.!?]+", text) if _norm(s)]
    if sentences and is_only_goodbye(sentences[-1]):
        return True
    if _NOT_YET.search(t):
        return False
    if _MENTION.search(t) and not _WANTS_TO_SAY.search(t):
        return False
    return bool(_AT_END.fullmatch(t))
