"""The Arabic half of goodbye.py (Saudi dialect first). Same rules, used for any text with Arabic in it."""

import re

_ARABIC = re.compile(r"[\u0621-\u064A]")

_FILLER = (r"(?:و?(?:طيب|خلاص|اوكي|اوك|تمام|ايه|اي|ايوه|نعم|لا|بس|يلا|يالله|والله|الحين|اليوم|هيا|يا هيا|"
           r"شكرا(?: لك| لكم| جزيلا| كثير)?|مشكور|مشكوره|تسلم|تسلمين|(?:الله )?يعطيك العافيه|ما قصرت|ما قصرتي|"
           r"علي وقتك|علي المقابله|لو سمحت|لو سمحتي|معليش|اسف|اسفه|ممم|اممم|ok|okay|thanks|thank you))")
_FAREWELL = (r"(?:و?مع السلامه|و?في امان الله|و?فمان الله|و?الي اللقاء|باي(?: باي)*|bye(?: bye)*|goodbye|"
             r"(?:ا|ن)شوفك(?: بعدين| علي خير)|تصبحين? علي خير)")
_WANT = (r"(?:ابغي|ابغا|ابي|اريد|ودي|حاب|حابه|بغيت|ممكن|نقدر|اقدر|تقدرين|خلنا|خلينا|خليني|لازم|"
         r"(?:ابغي|ابي|ودي) (?:اننا|اني|ان))")
_VERB = r"(?:ا|ن|ت)?(?:وقف|نهي|خلص|قفل|سكر|كتفي|طلع)(?:ي)?"
_THING = r"(?:هال|ال)(?:مقابله|مكالمه|جلسه|انترفيو|interview)"
_HERE = r"(?:هنا|هني|الحين|كذا|عند هالحد)"
_STOP = (rf"(?:{_WANT} {_VERB} (?:{_THING}(?: {_HERE})?|{_HERE})"
         rf"|(?:وقف|وقفي|انهي|خلصي|قفلي|سكري) {_THING}(?: {_HERE})?"
         r"|(?:لازم|مضطر|مضطره|ابغي|ابي) (?:امشي|اروح|استاذن))")
_END = rf"(?:{_FAREWELL}|{_STOP})"

# On its own, "I want to stop" is clear without saying what; inside an answer it is not.
_ONLY_END = rf"(?:{_END}|{_WANT} {_VERB})"
_ONLY = re.compile(rf"(?:{_FILLER} )*{_ONLY_END}(?: (?:{_FILLER}|{_ONLY_END}))*")
_AT_END = re.compile(rf"(?:^|.* ){_END}(?: {_FILLER})*")
# "المودل يرد مع السلامة": talking about a goodbye, not saying one.
_MENTION = re.compile(r"(?:^| )(?:و|ف)?(?:قال|قالت|قالوا|قلت|قلنا|يقول|تقول|نقول|يرد|ترد|يطبع|تطبع|يكتب|يرجع|كلمه|رساله|جمله) "
                      rf"(?:له |لهم |لي )?{_FAREWELL}(?: {_FILLER})*$")
_NOT_YET = re.compile(rf"(?:^| )(?:ما|مو|مب|لا) (?:{_WANT}) {_VERB}(?: |$)")

_HELLO = re.compile(r"(?:(?:هلا|هلا والله|اهلا|اهلين|مرحبا|الو|السلام عليكم|وعليكم السلام|صباح الخير|مساء الخير|هاي|"
                    r"يا هيا|هيا|طيب|ايه|نعم|تمام|جاهز|جاهزه|انا جاهز|انا جاهزه|يلا|نبدا|خلنا نبدا|"
                    r"(?:هل )?(?:تسمعيني|تسمعني|تسمعوني)|انت موجوده|فيه احد|في احد|معاي|معي|شغال|الصوت واضح|"
                    r"كيف حالك|كيفك|hello|hi|ok|okay|test) ?)+")


def has_arabic(text: str) -> bool:
    return bool(_ARABIC.search(text))


def _norm(text: str) -> str:
    """One spelling for letters people and speech-to-text write in different ways."""
    text = re.sub(r"[\u064B-\u0652\u0670\u0640]", "", text.lower())  # vowel marks, stretching
    text = text.translate(str.maketrans("أإآٱىة", "ااااي" + "ه"))
    return re.sub(r"[^\u0621-\u064Aa-z0-9]+", " ", text).strip()


def is_only_goodbye(text: str) -> bool:
    return bool(_ONLY.fullmatch(_norm(text)))


def is_only_hello(text: str) -> bool:
    return bool(_HELLO.fullmatch(_norm(text)))


def wants_to_end(text: str) -> bool:
    t = _norm(text)
    if _ONLY.fullmatch(t):
        return True
    sentences = [s for s in re.split(r"[.!?؟]+", text) if _norm(s)]
    if sentences and is_only_goodbye(sentences[-1]):
        return True
    if _NOT_YET.search(t) or _MENTION.search(t):
        return False
    return bool(_AT_END.fullmatch(t))
