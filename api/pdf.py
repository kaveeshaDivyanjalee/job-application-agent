"""Make the PDF files the user downloads: the approved cover letter and the skill report.

fpdf2 is a small, free, pure-Python PDF library (works the same on Windows, macOS and Linux).
The built-in PDF fonts only know basic Latin characters, so `_clean` swaps curly quotes,
long dashes and similar characters for plain ones before writing.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from fpdf import FPDF

REPLACE = {
    "‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-",
    "…": "...", "•": "-", " ": " ", "→": "->", "·": "-",
}


def _clean(text: str) -> str:
    for bad, good in REPLACE.items():
        text = text.replace(bad, good)
    return text.encode("latin-1", "replace").decode("latin-1")


def _new_pdf() -> FPDF:
    pdf = FPDF(format="A4")
    pdf.set_margins(25, 25, 25)
    pdf.set_auto_page_break(auto=True, margin=22)
    pdf.add_page()
    return pdf


def letter_pdf(letter: str) -> bytes:
    """A plain, professional letter: today's date, then the approved text."""
    pdf = _new_pdf()
    pdf.set_font("Times", size=12)
    pdf.cell(0, 6, _clean(date.today().strftime("%d %B %Y")), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(8)
    for para in letter.strip().split("\n"):
        if para.strip():
            pdf.multi_cell(0, 6.2, _clean(para.strip()), align="L", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)
    return bytes(pdf.output())


def report_pdf(job: dict[str, Any], gaps: dict[str, Any], resources: list[dict[str, Any]]) -> bytes:
    """Match score, matched and missing skills, and the free learning plan with clickable links."""
    pdf = _new_pdf()
    ink, muted, blue = (21, 33, 43), (90, 102, 114), (31, 79, 216)

    def heading(text: str, size: float = 13, gap: float = 6) -> None:
        pdf.ln(gap)
        pdf.set_font("Helvetica", "B", size)
        pdf.set_text_color(*ink)
        pdf.multi_cell(0, 7, _clean(text), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1)

    def body(text: str, color=ink) -> None:
        pdf.set_font("Helvetica", size=10.5)
        pdf.set_text_color(*color)
        pdf.multi_cell(0, 5.6, _clean(text), align="L", new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "B", 18)
    pdf.set_text_color(*ink)
    pdf.multi_cell(0, 9, _clean(f"{job.get('job_title', 'Job')} at {job.get('company', '')}"),
                   new_x="LMARGIN", new_y="NEXT")
    body(f"Skill report, {date.today().strftime('%d %B %Y')}", muted)

    score = float(gaps.get("match_score", 0))
    heading(f"Skill match: {int(score + 0.5)} / 100", 14, 8)  # same rounding as the web page
    # simple score bar
    x, y, w = pdf.l_margin, pdf.get_y() + 1, pdf.w - pdf.l_margin - pdf.r_margin
    pdf.set_fill_color(230, 234, 238)
    pdf.rect(x, y, w, 3, style="F")
    pdf.set_fill_color(*blue)
    pdf.rect(x, y, w * max(0, min(100, score)) / 100, 3, style="F")
    pdf.ln(7)
    body("Must-have skills count twice as much as nice-to-have skills.", muted)

    heading("Skills you have")
    for m in gaps.get("matched", []) or []:
        same = m["evidence"].strip().lower() == m["required"].strip().lower()
        body(f"- {m['required']}" + ("" if same else f"  (from your CV: {m['evidence']})"))
    if not gaps.get("matched"):
        body("No direct matches found.", muted)

    heading("Must-have skills to learn")
    for s in gaps.get("missing_must_have", []) or ["None. You have every must-have skill."]:
        body(f"- {s}")

    heading("Nice-to-have skills to learn")
    for s in gaps.get("missing_nice_to_have", []) or ["None."]:
        body(f"- {s}")

    if resources:
        heading("Free learning plan")
        for group in resources:
            pdf.ln(1)
            pdf.set_font("Helvetica", "B", 11)
            pdf.set_text_color(*ink)
            pdf.cell(0, 6, _clean(group["skill"]), new_x="LMARGIN", new_y="NEXT")
            for r in group["resources"]:
                pdf.set_font("Helvetica", "U", 10.5)
                pdf.set_text_color(*blue)
                pdf.multi_cell(0, 5.6, _clean(f"{r['title']}"), link=r["url"], new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())
