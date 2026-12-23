"""Renders a graded interview Report as Markdown and as PDF."""

from datetime import datetime
from pathlib import Path

from fpdf import FPDF

from app.evaluator import LEVEL_NAMES, Report

# Fixed words of the report in each language.
TEXT = {
    "en": {
        "title": "Haya · Mock interview report", "role": "Role", "level": "Level", "date": "Date",
        "no_level": "level not given", "levels": LEVEL_NAMES,
        "answered": "Questions answered: {n} of {total} ({score})",
        "summary": "Summary", "strengths": "Strengths", "improve": "Areas to improve",
        "structure": "Answer structure", "by_question": "Question by question", "verdict": "Verdict",
        "your_answer": "Your answer", "you_said": "What you said", "why": "Why",
        "strong": "A strong answer would cover",
        "note": "The transcript was made by speech recognition, so small wording errors in quotes are expected.",
        "footer": "Haya Interviewer  ·  mock interview report  ·  page {page}",
        "verdicts": {"correct": "Correct", "partially_correct": "Partially correct",
                     "incorrect": "Incorrect", "not_answered": "Not answered"},
    },
    "ar": {
        "title": "هيا · تقرير المقابلة التجريبية", "role": "الوظيفة", "level": "المستوى", "date": "التاريخ",
        "no_level": "المستوى غير محدد",
        "levels": {"0-1": "مبتدئ (0-1 سنة)", "1-3": "1-3 سنوات", "3-5": "3-5 سنوات", "5+": "خبير (أكثر من 5 سنوات)"},
        "answered": "الأسئلة المطروحة: {n} من {total} ({score})",
        "summary": "الملخص", "strengths": "نقاط القوة", "improve": "نقاط للتحسين",
        "structure": "ترتيب الإجابات", "by_question": "سؤال بسؤال", "verdict": "التقييم",
        "your_answer": "إجابتك", "you_said": "ما قلته", "why": "السبب", "strong": "ما تغطيه الإجابة القوية",
        "note": "كُتب نص المقابلة بالتعرف الآلي على الصوت، لذلك قد تظهر أخطاء بسيطة في الاقتباسات.",
        "footer": "هيا  ·  تقرير المقابلة التجريبية  ·  صفحة {page}",
        "verdicts": {"correct": "صحيحة", "partially_correct": "صحيحة جزئيًا",
                     "incorrect": "غير صحيحة", "not_answered": "بدون إجابة"},
    },
}
_AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
VERDICT_COLOR = {  # RGB for the PDF verdict label
    "correct": (22, 128, 61),
    "partially_correct": (180, 110, 0),
    "incorrect": (190, 30, 45),
    "not_answered": (110, 110, 110),
}


def _date(r: Report) -> str:
    try:
        d = datetime.fromisoformat(r.transcript.started_at)
        if r.transcript.language == "ar":
            return f"{d.day} {_AR_MONTHS[d.month - 1]} {d.year}"
        return d.strftime("%d %b %Y")
    except ValueError:
        return r.transcript.started_at[:10]


def _scoreline(r: Report) -> str:
    labels = TEXT[r.transcript.language]["verdicts"]
    counts = {k: 0 for k in labels}
    for e in r.evaluations:
        counts[e.verdict] += 1
    if r.transcript.language == "ar":
        return "، ".join(f"{labels[k]}: {n}" for k, n in counts.items() if n)
    return ", ".join(f"{n} {labels[k].lower()}" for k, n in counts.items() if n)


# ---- Markdown -----------------------------------------------------------------------


def to_markdown(r: Report) -> str:
    t, o = r.transcript, r.overall
    T = TEXT[t.language]
    out = [
        f"# {T['title']}",
        "",
        f"**{T['role']}:** {t.role_title}  ",
        f"**{T['level']}:** {T['levels'].get(t.level or '', T['no_level'])}  ",
        f"**{T['date']}:** {_date(r)}  ",
        "**" + T["answered"].format(n=len(r.evaluations), total=len(t.questions), score=_scoreline(r)).replace(":", ":**", 1),
        "",
        f"## {T['summary']}",
        "",
        o.summary,
        "",
        f"### {T['strengths']}",
        "",
        *[f"- {s}" for s in o.strengths],
        "",
        f"### {T['improve']}",
        "",
        *[f"- {s}" for s in o.weak_areas],
        "",
        f"### {T['structure']}",
        "",
        o.structure_feedback,
        "",
        f"## {T['by_question']}",
    ]
    for i, e in enumerate(r.evaluations, 1):
        out += ["", f"### {i}. {e.question}", "", f"**{T['verdict']}: {T['verdicts'][e.verdict]}**", "",
                f"**{T['your_answer']}:** {e.answer_summary}", ""]
        if e.evidence:
            out += [f"**{T['you_said']}:**", "", *[f"> \"{q}\"" for q in e.evidence], ""]
        out += [f"**{T['why']}:** {e.explanation}", ""]
        if e.ideal_answer:
            out += [f"**{T['strong']}:** {e.ideal_answer}", ""]
    out += ["---", "",
            f"*{T['note']}*"]
    return "\n".join(out) + "\n"


# ---- PDF ------------------------------------------------------------------------------

# Unicode fonts (regular, bold), first one found wins: Arial on macOS, DejaVu on Linux servers
# (installed in backend/Dockerfile). Without either, Helvetica with plain-ASCII punctuation.
_FONTS = [
    (Path("/System/Library/Fonts/Supplemental/Arial.ttf"), Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")),
    (Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"), Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")),
]


class _PDF(FPDF):
    def __init__(self, language: str = "en") -> None:
        super().__init__(format="A4")
        self.set_margins(18, 18, 18)
        self.set_auto_page_break(True, margin=18)
        font = next(((r, b) for r, b in _FONTS if r.exists() and b.exists()), None)
        if font:
            self.add_font("Body", "", str(font[0]))
            self.add_font("Body", "B", str(font[1]))
            self.add_font("Body", "I", str(font[0]))
            self.unicode = True
        else:
            self.unicode = False
        self.family = "Body" if self.unicode else "Helvetica"
        self.language = language
        self.rtl = language == "ar"
        self.side = "R" if self.rtl else "L"  # the side text starts from
        if self.rtl:
            if not self.unicode:
                raise RuntimeError("an Arabic report needs Arial or DejaVu Sans installed")
            self.set_text_shaping(True)  # joins Arabic letters and orders mixed Arabic/English lines

    def txt(self, s: str) -> str:
        if self.rtl:  # start mark: keeps a line that begins with an English word right-to-left
            return "\u200f" + s
        if self.unicode:
            return s
        # Core fonts are latin-1 only: swap common typographic characters.
        for a, b in {"\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"', "\u2014": "-",
                     "\u2013": "-", "\u2026": "...", "\u2022": "-"}.items():
            s = s.replace(a, b)
        return s.encode("latin-1", "replace").decode("latin-1")

    def header(self) -> None:
        """Faint diagonal "Haya Interviewer" watermark, drawn first so content sits on top."""
        x, y = self.get_x(), self.get_y()
        self.set_font(self.family, "B", 54)
        self.set_text_color(238, 239, 244)  # very light grey: white would not show on a white page
        text = "Haya Interviewer"
        w = self.get_string_width(text)
        cx, cy = self.w / 2, self.h / 2
        with self.rotation(35, cx, cy):
            self.text(cx - w / 2, cy, text)
        self.set_xy(x, y)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font(self.family, "", 8)
        self.set_text_color(130, 130, 130)
        self.cell(0, 6, self.txt(TEXT[self.language]["footer"].format(page=self.page_no())), align="C")

    # helpers
    def heading(self, s: str, size: float = 14, top: float = 6) -> None:
        self.ln(top)
        self.set_font(self.family, "B", size)
        self.set_text_color(20, 20, 20)
        self.multi_cell(0, size * 0.5, self.txt(s), align=self.side, new_x="LMARGIN", new_y="NEXT")
        self.ln(1.5)

    def para(self, s: str, size: float = 10.5, color=(40, 40, 40), style: str = "") -> None:
        self.set_font(self.family, style, size)
        self.set_text_color(*color)
        self.multi_cell(0, 5.4, self.txt(s), align=self.side, new_x="LMARGIN", new_y="NEXT")
        self.ln(1.5)

    def label_para(self, label: str, s: str) -> None:
        self.set_font(self.family, "B", 10.5)
        self.set_text_color(40, 40, 40)
        self.multi_cell(0, 5.4, self.txt(label), align=self.side, new_x="LMARGIN", new_y="NEXT")
        self.para(s)

    def bullets(self, items: list[str]) -> None:
        for it in items:
            self.set_font(self.family, "", 10.5)
            self.set_text_color(40, 40, 40)
            if not self.rtl:
                self.set_x(self.l_margin + 2)
            self.multi_cell(self.epw - 2 if self.rtl else 0, 5.4, self.txt(f"•  {it}") if self.unicode else self.txt(f"-  {it}"), align=self.side, new_x="LMARGIN", new_y="NEXT")
            self.ln(0.8)
        self.ln(1)

    def quote(self, s: str) -> None:
        self.set_font(self.family, "I", 10)
        self.set_text_color(70, 70, 70)
        x, y = self.l_margin + 3, self.get_y()
        if not self.rtl:
            self.set_x(x + 3)
        self.multi_cell(self.epw - 6, 5.2, self.txt(f"«{s}»" if self.rtl else f"\u201c{s}\u201d" if self.unicode else f'"{s}"'), align=self.side, new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(200, 200, 200)
        self.set_line_width(0.6)
        if self.rtl:
            x = self.w - self.r_margin - 3
        self.line(x, y + 0.5, x, self.get_y() - 0.5)
        self.ln(1.2)


def to_pdf(r: Report, path: Path) -> None:
    t, o = r.transcript, r.overall
    T = TEXT[t.language]
    pdf = _PDF(t.language)
    pdf.add_page()

    pdf.set_font(pdf.family, "B", 20)
    pdf.set_text_color(15, 15, 15)
    pdf.multi_cell(0, 10, pdf.txt(T["title"] if pdf.unicode else "Haya - Mock interview report"), align=pdf.side, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)
    meta = (f"{t.role_title}  ·  {T['levels'].get(t.level or '', T['no_level'])}  ·  {_date(r)}"
            if pdf.unicode else f"{t.role_title} | {T['levels'].get(t.level or '', T['no_level'])} | {_date(r)}")
    pdf.para(meta, size=10, color=(100, 100, 100))
    pdf.para(T["answered"].format(n=len(r.evaluations), total=len(t.questions), score=_scoreline(r)),
             size=10, color=(100, 100, 100))

    pdf.heading(T["summary"], 15, top=3)
    pdf.para(o.summary)
    pdf.heading(T["strengths"], 12, top=2)
    pdf.bullets(o.strengths)
    pdf.heading(T["improve"], 12, top=2)
    pdf.bullets(o.weak_areas)
    pdf.heading(T["structure"], 12, top=2)
    pdf.para(o.structure_feedback)

    pdf.heading(T["by_question"], 15, top=6)
    for i, e in enumerate(r.evaluations, 1):
        if pdf.get_y() > pdf.h - 60:  # don't start a question at the very bottom of a page
            pdf.add_page()
        pdf.heading(f"{i}. {e.question}", 11.5, top=3)
        pdf.set_font(pdf.family, "B", 10.5)
        pdf.set_text_color(*VERDICT_COLOR[e.verdict])
        pdf.cell(0, 6, pdf.txt(T["verdicts"][e.verdict]), align=pdf.side, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1)
        pdf.label_para(T["your_answer"], e.answer_summary)
        if e.evidence:
            pdf.set_font(pdf.family, "B", 10.5)
            pdf.set_text_color(40, 40, 40)
            pdf.multi_cell(0, 5.4, pdf.txt(T["you_said"]), align=pdf.side, new_x="LMARGIN", new_y="NEXT")
            for q in e.evidence:
                pdf.quote(q)
            pdf.ln(0.5)
        pdf.label_para(T["why"], e.explanation)
        if e.ideal_answer:
            pdf.label_para(T["strong"], e.ideal_answer)

    pdf.ln(4)
    pdf.para(T["note"],
             size=8.5, color=(130, 130, 130))
    pdf.output(str(path))
