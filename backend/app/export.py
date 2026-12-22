"""Renders a graded interview Report as Markdown and as PDF."""

from datetime import datetime
from pathlib import Path

from fpdf import FPDF

from app.evaluator import LEVEL_NAMES, Report

VERDICT_LABEL = {
    "correct": "Correct",
    "partially_correct": "Partially correct",
    "incorrect": "Incorrect",
    "not_answered": "Not answered",
}
VERDICT_COLOR = {  # RGB for the PDF verdict label
    "correct": (22, 128, 61),
    "partially_correct": (180, 110, 0),
    "incorrect": (190, 30, 45),
    "not_answered": (110, 110, 110),
}


def _date(r: Report) -> str:
    try:
        return datetime.fromisoformat(r.transcript.started_at).strftime("%d %b %Y")
    except ValueError:
        return r.transcript.started_at[:10]


def _scoreline(r: Report) -> str:
    counts = {k: 0 for k in VERDICT_LABEL}
    for e in r.evaluations:
        counts[e.verdict] += 1
    return ", ".join(f"{n} {VERDICT_LABEL[k].lower()}" for k, n in counts.items() if n)


# ---- Markdown -----------------------------------------------------------------------


def to_markdown(r: Report) -> str:
    t, o = r.transcript, r.overall
    out = [
        "# Haya · Mock interview report",
        "",
        f"**Role:** {t.role_title}  ",
        f"**Level:** {LEVEL_NAMES.get(t.level or '', 'not given')}  ",
        f"**Date:** {_date(r)}  ",
        f"**Questions answered:** {len(r.evaluations)} of {len(t.questions)} ({_scoreline(r)})",
        "",
        "## Summary",
        "",
        o.summary,
        "",
        "### Strengths",
        "",
        *[f"- {s}" for s in o.strengths],
        "",
        "### Areas to improve",
        "",
        *[f"- {s}" for s in o.weak_areas],
        "",
        "### Answer structure",
        "",
        o.structure_feedback,
        "",
        "## Question by question",
    ]
    for i, e in enumerate(r.evaluations, 1):
        out += ["", f"### {i}. {e.question}", "", f"**Verdict: {VERDICT_LABEL[e.verdict]}**", "",
                f"**Your answer:** {e.answer_summary}", ""]
        if e.evidence:
            out += ["**What you said:**", "", *[f"> \"{q}\"" for q in e.evidence], ""]
        out += [f"**Why:** {e.explanation}", ""]
        if e.ideal_answer:
            out += [f"**A strong answer would cover:** {e.ideal_answer}", ""]
    out += ["---", "",
            "*The transcript was made by speech recognition, so small wording errors in quotes are expected.*"]
    return "\n".join(out) + "\n"


# ---- PDF ------------------------------------------------------------------------------

# Unicode fonts (regular, bold), first one found wins: Arial on macOS, DejaVu on Linux servers
# (installed in backend/Dockerfile). Without either, Helvetica with plain-ASCII punctuation.
_FONTS = [
    (Path("/System/Library/Fonts/Supplemental/Arial.ttf"), Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")),
    (Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"), Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")),
]


class _PDF(FPDF):
    def __init__(self) -> None:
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

    def txt(self, s: str) -> str:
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
        self.cell(0, 6, self.txt(f"Haya Interviewer  ·  mock interview report  ·  page {self.page_no()}"), align="C")

    # helpers
    def heading(self, s: str, size: float = 14, top: float = 6) -> None:
        self.ln(top)
        self.set_font(self.family, "B", size)
        self.set_text_color(20, 20, 20)
        self.multi_cell(0, size * 0.5, self.txt(s), align="L", new_x="LMARGIN", new_y="NEXT")
        self.ln(1.5)

    def para(self, s: str, size: float = 10.5, color=(40, 40, 40), style: str = "") -> None:
        self.set_font(self.family, style, size)
        self.set_text_color(*color)
        self.multi_cell(0, 5.4, self.txt(s), align="L", new_x="LMARGIN", new_y="NEXT")
        self.ln(1.5)

    def label_para(self, label: str, s: str) -> None:
        self.set_font(self.family, "B", 10.5)
        self.set_text_color(40, 40, 40)
        self.multi_cell(0, 5.4, self.txt(label), align="L", new_x="LMARGIN", new_y="NEXT")
        self.para(s)

    def bullets(self, items: list[str]) -> None:
        for it in items:
            self.set_font(self.family, "", 10.5)
            self.set_text_color(40, 40, 40)
            self.set_x(self.l_margin + 2)
            self.multi_cell(0, 5.4, self.txt(f"•  {it}") if self.unicode else self.txt(f"-  {it}"), align="L", new_x="LMARGIN", new_y="NEXT")
            self.ln(0.8)
        self.ln(1)

    def quote(self, s: str) -> None:
        self.set_font(self.family, "I", 10)
        self.set_text_color(70, 70, 70)
        x, y = self.l_margin + 3, self.get_y()
        self.set_x(x + 3)
        self.multi_cell(self.epw - 6, 5.2, self.txt(f"\u201c{s}\u201d" if self.unicode else f'"{s}"'), align="L", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(200, 200, 200)
        self.set_line_width(0.6)
        self.line(x, y + 0.5, x, self.get_y() - 0.5)
        self.ln(1.2)


def to_pdf(r: Report, path: Path) -> None:
    t, o = r.transcript, r.overall
    pdf = _PDF()
    pdf.add_page()

    pdf.set_font(pdf.family, "B", 20)
    pdf.set_text_color(15, 15, 15)
    pdf.multi_cell(0, 10, pdf.txt("Haya · Mock interview report" if pdf.unicode else "Haya - Mock interview report"), align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)
    meta = (f"{t.role_title}  ·  {LEVEL_NAMES.get(t.level or '', 'level not given')}  ·  {_date(r)}"
            if pdf.unicode else f"{t.role_title} | {LEVEL_NAMES.get(t.level or '', 'level not given')} | {_date(r)}")
    pdf.para(meta, size=10, color=(100, 100, 100))
    pdf.para(f"Questions answered: {len(r.evaluations)} of {len(t.questions)} ({_scoreline(r)})",
             size=10, color=(100, 100, 100))

    pdf.heading("Summary", 15, top=3)
    pdf.para(o.summary)
    pdf.heading("Strengths", 12, top=2)
    pdf.bullets(o.strengths)
    pdf.heading("Areas to improve", 12, top=2)
    pdf.bullets(o.weak_areas)
    pdf.heading("Answer structure", 12, top=2)
    pdf.para(o.structure_feedback)

    pdf.heading("Question by question", 15, top=6)
    for i, e in enumerate(r.evaluations, 1):
        if pdf.get_y() > pdf.h - 60:  # don't start a question at the very bottom of a page
            pdf.add_page()
        pdf.heading(f"{i}. {e.question}", 11.5, top=3)
        pdf.set_font(pdf.family, "B", 10.5)
        pdf.set_text_color(*VERDICT_COLOR[e.verdict])
        pdf.cell(0, 6, pdf.txt(VERDICT_LABEL[e.verdict]), align="L", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1)
        pdf.label_para("Your answer", e.answer_summary)
        if e.evidence:
            pdf.set_font(pdf.family, "B", 10.5)
            pdf.set_text_color(40, 40, 40)
            pdf.multi_cell(0, 5.4, pdf.txt("What you said"), align="L", new_x="LMARGIN", new_y="NEXT")
            for q in e.evidence:
                pdf.quote(q)
            pdf.ln(0.5)
        pdf.label_para("Why", e.explanation)
        if e.ideal_answer:
            pdf.label_para("A strong answer would cover", e.ideal_answer)

    pdf.ln(4)
    pdf.para("The transcript was made by speech recognition, so small wording errors in quotes are expected.",
             size=8.5, color=(130, 130, 130))
    pdf.output(str(path))
