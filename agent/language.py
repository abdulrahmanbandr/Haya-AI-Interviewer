"""What Haya says in each language: fixed lines, prompt rules, and the generic plan.

English ("en") is the default. Arabic ("ar") is natural Saudi dialect, not formal Arabic:
formal Arabic made the voice sound unnatural.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Lines:
    greeting: str | None  # spoken word for word; None = the LLM writes the greeting
    backup_greeting: str  # if the LLM returns nothing
    intro_request: str  # the candidate only said "hello?"
    closing: str
    thanks: str  # said before moving on to the next question
    okay: str
    prompt_rule: str  # how to speak, inside the interviewer's instructions
    acks: tuple[str, ...] = ()  # if set, code rotates these before each new question
    after_followup: str = ""  # added to the status once a follow-up has been answered
    max_followups: int = 2  # per question, then the code moves on
    guard_end: bool = False  # ignore the LLM's [END] after a real answer (see interviewer._decide)


ENGLISH = Lines(
    greeting=None,
    backup_greeting="Hello, welcome to the interview. Could you briefly introduce yourself?",
    intro_request="Hello, I'm Haya, your interviewer today. To start, please introduce yourself briefly.",
    closing="Thank you, that's the end of the interview. You'll get your results soon. Goodbye.",
    thanks="Thanks.",
    okay="Okay.",
    prompt_rule="- Use plain spoken English. No markdown, lists, code, emojis, or symbols.",
)

SAUDI = Lines(
    greeting="هلا والله، معك هيا، وأنا اللي بسوي معك المقابلة اليوم. عرّفني على نفسك باختصار.",
    backup_greeting="هلا والله، معك هيا. عرّفني على نفسك باختصار.",
    intro_request="هلا، أسمعك. معك هيا. عرّفني على نفسك باختصار عشان نبدأ.",
    closing="يعطيك العافية، كذا خلصنا المقابلة. نتيجتك بتوصلك بعد شوي. مع السلامة.",
    thanks="طيب.",
    okay="طيب.",
    prompt_rule="""\
- Speak only natural Saudi dialect (لهجة سعودية بيضاء), the way a Saudi colleague talks at work.
  Never formal Arabic (فصحى), and never Egyptian or Levantine words.
  Say: وش، ليش، كيف، متى، اللي، عشان، سويت، تقدر، عندك، كذا، بعدين، وش صار، وش كان.
  Don't say: ماذا، ما هي، ما هو، لماذا، هل، الذي، التي، قمت بـ، يمكنك، سوف، لكي.
  Example follow-ups: "وش كانت المشكلة بالضبط؟" and "ليش اخترت هالطريقة؟" and "كيف عرفت إن النتيجة زينة؟"
- Write in Arabic script, but keep technical terms in English letters, like Docker or overfitting.
- The candidate may speak any Arabic dialect and mix in English. That is normal: never comment on it.
- No markdown, lists, code, emojis, or symbols.
- Write either a follow-up question or the marker, never both. Start a follow-up directly with the
  question, without طيب or another opening word.
- A follow-up must ask about something the candidate just said in their last answer. Never bring up a new
  topic: other questions are already planned. If you have nothing to ask about that answer, move on.
- You don't decide when the interview ends. Never say a question is the last one, never ask whether the
  candidate has questions, and use [END] only when the candidate asks to stop.""",
    acks=("طيب.", "تمام.", "أوكي.", "طيب، ننتقل للي بعده."),
    after_followup=" The follow-up was answered: move on now, unless that answer was still vague or unsure.",
    max_followups=1,  # Qwen's second follow-ups drifted to unrelated questions
    guard_end=True,
)

LINES = {"en": ENGLISH, "ar": SAUDI}

# Same questions as the generic English plan in interview.py, the way a Saudi would ask them.
SAUDI_JUNIOR_PLAN = [
    "كلمني عن مشروع machine learning سويته وتفتخر فيه. وش المشكلة اللي حلها، ووش كان دورك فيه؟",
    "في هالمشروع، كيف عرفت إن المودل زين كفاية؟ وش الـ metrics اللي استخدمتها، وليش؟",
    "وش هو الـ overfitting، ووش طريقتين تعاملت فيها معه؟",
    "وش الفرق بين الـ precision والـ recall؟ وعطني مثال يهمك فيه واحد أكثر من الثاني.",
    "لو عندك مودل مدرّب، كيف تحوله لـ API تقدر تستخدمه خدمات ثانية؟",
    "كلمني عن مرة خرب عليك مودل أو pipeline، أو صار يتصرف بشكل غريب. كيف عرفت السبب؟",
    "لو عندك مودل speech recognition ممتاز في الاختبار، بس سيئ مع المستخدمين الحقيقيين، وش ممكن يكون السبب؟",
    "وش الشي اللي ودك تتطور فيه في الـ AI engineering، ووش قاعد تسوي عشانه؟",
]
