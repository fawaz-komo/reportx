"""PDF rendering of a report, built from the same block model as the Markdown and HTML exports.

Safety notes:
  * Every piece of text is XML-escaped before it reaches ReportLab's mini-markup, so user content can
    never inject tags (including ReportLab's <img>, <a> or <font> tags).
  * Author-written Markdown is parsed with markdown-it (raw HTML and images disabled) and mapped onto a
    small whitelist of formatting. Links are printed as text with the URL in parentheses, never as live links.
  * Text is set in the bundled DejaVu Sans and DejaVu Sans Mono fonts (app/fonts, see LICENSE there),
    embedded as subsets, so Latin, Greek, Cyrillic and most symbols print correctly. Characters the
    fonts have no glyph for (CJK, emoji, some scripts) are replaced with "?" rather than a blank box.
  * The PDF carries no embedded scripts and no file attachments.
"""

from __future__ import annotations

import io
import re
from functools import lru_cache
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from markdown_it import MarkdownIt
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    ListFlowable,
    ListItem,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.services.reports import Block, Cell, neutralize_markdown

_md = MarkdownIt("commonmark", {"html": False, "linkify": False, "breaks": False}).disable("image")

SEV_COLORS = {
    "critical": "#b4232f",
    "high": "#c4570c",
    "medium": "#9a7400",
    "low": "#1f7a4d",
    "informational": "#445566",
}
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_URL_OK = re.compile(r"^https?://", re.I)

FONT_DIR = Path(__file__).resolve().parent.parent / "fonts"
SANS, SANS_B, SANS_I, SANS_BI = "ReportX", "ReportX-Bold", "ReportX-Oblique", "ReportX-BoldOblique"
MONO, MONO_B = "ReportXMono", "ReportXMono-Bold"
_FONT_FILES = {
    SANS: "DejaVuSans.ttf",
    SANS_B: "DejaVuSans-Bold.ttf",
    SANS_I: "DejaVuSans-Oblique.ttf",
    SANS_BI: "DejaVuSans-BoldOblique.ttf",
    MONO: "DejaVuSansMono.ttf",
    MONO_B: "DejaVuSansMono-Bold.ttf",
}


@lru_cache(maxsize=1)
def _fonts() -> tuple[frozenset[int], frozenset[int]]:
    """Register the bundled fonts once; return the code points every sans face and every mono face can draw."""
    cmaps: dict[str, frozenset[int]] = {}
    for name, filename in _FONT_FILES.items():
        font = TTFont(name, str(FONT_DIR / filename))
        pdfmetrics.registerFont(font)
        cmaps[name] = frozenset(font.face.charToGlyph)
    # <b>/<i> in Paragraph markup switch faces through these mappings.
    for family, faces in ((SANS, (SANS, SANS_B, SANS_I, SANS_BI)), (MONO, (MONO, MONO_B, MONO, MONO_B))):
        pdfmetrics.registerFontFamily(family, normal=faces[0], bold=faces[1], italic=faces[2], boldItalic=faces[3])
    sans = cmaps[SANS] & cmaps[SANS_B] & cmaps[SANS_I] & cmaps[SANS_BI]
    mono = cmaps[MONO] & cmaps[MONO_B]
    return sans, mono


def clean(value: Any, mono: bool = False) -> str:
    """Strip control characters and replace anything the bundled fonts cannot draw with "?"."""
    glyphs = _fonts()[1 if mono else 0]
    text = _CONTROL.sub("", str(value))
    return "".join(c if c in "\t\n\r" or ord(c) in glyphs else "?" for c in text)


def esc(value: Any, mono: bool = False) -> str:
    return escape(clean(value, mono))


def _styles() -> dict[str, ParagraphStyle]:
    _fonts()
    base = getSampleStyleSheet()
    body = ParagraphStyle("Body", parent=base["BodyText"], fontName=SANS, fontSize=9.5, leading=13.5, alignment=TA_LEFT, spaceAfter=5, wordWrap="CJK")
    return {
        "body": body,
        "title": ParagraphStyle("Title", parent=base["Title"], fontName=SANS_B, fontSize=22, leading=26, alignment=TA_LEFT, spaceAfter=12),
        "h2": ParagraphStyle("H2", parent=body, fontName=SANS_B, fontSize=15, leading=19, spaceBefore=16, spaceAfter=7, keepWithNext=1),
        "h3": ParagraphStyle("H3", parent=body, fontName=SANS_B, fontSize=12, leading=15, spaceBefore=12, spaceAfter=5, keepWithNext=1),
        "h4": ParagraphStyle("H4", parent=body, fontName=SANS_B, fontSize=9, leading=12, spaceBefore=8, spaceAfter=3, textColor=colors.HexColor("#5a6877"), keepWithNext=1),
        "cell": ParagraphStyle("Cell", parent=body, fontSize=8.5, leading=11, spaceAfter=0),
        "head": ParagraphStyle("Head", parent=body, fontName=SANS_B, fontSize=8.5, leading=11, spaceAfter=0),
        "code": ParagraphStyle("Code", parent=body, fontName=MONO, fontSize=8, leading=10, backColor=colors.HexColor("#f3f5f7"), borderPadding=5, spaceAfter=8),
        "quote": ParagraphStyle("Quote", parent=body, leftIndent=12, textColor=colors.HexColor("#44515f")),
    }


# ----------------------------------------------------------------------------- Markdown -> flowables


def _inline(children: list) -> str:
    out: list[str] = []
    stack: list[str] = []
    for t in children or []:
        k = t.type
        if k == "text":
            out.append(esc(t.content))
        elif k in ("softbreak", "hardbreak"):
            out.append("<br/>" if k == "hardbreak" else " ")
        elif k == "code_inline":
            out.append(f'<font face="{MONO}">{esc(t.content, mono=True)}</font>')
        elif k == "strong_open":
            out.append("<b>")
        elif k == "strong_close":
            out.append("</b>")
        elif k == "em_open":
            out.append("<i>")
        elif k == "em_close":
            out.append("</i>")
        elif k == "link_open":
            href = t.attrGet("href") or ""
            stack.append(href if _URL_OK.match(href) else "")
        elif k == "link_close":
            href = stack.pop() if stack else ""
            if href:
                out.append(f" ({esc(href)})")
        elif k == "image":
            out.append(esc(t.content))
    return "".join(out)


def _markdown_flowables(text: str, st: dict[str, ParagraphStyle]) -> list:
    tokens = _md.parse(neutralize_markdown(text))
    flow: list = []
    list_stack: list[dict] = []
    quote = 0
    i = 0
    while i < len(tokens):
        t = tokens[i]
        k = t.type
        if k == "heading_open":
            level = min(int(t.tag[1:]) + 2, 4)  # author headings sit below the report's own headings
            flow.append(Paragraph(_inline(tokens[i + 1].children), st[f"h{level}"]))
            i += 3
            continue
        if k == "paragraph_open":
            style = st["quote"] if quote else st["body"]
            para = Paragraph(_inline(tokens[i + 1].children), style)
            if list_stack:
                list_stack[-1]["cur"].append(para)
            else:
                flow.append(para)
            i += 3
            continue
        if k in ("fence", "code_block"):
            block = Preformatted(clean(t.content.rstrip("\n"), mono=True), st["code"])
            (list_stack[-1]["cur"] if list_stack else flow).append(block)
        elif k in ("bullet_list_open", "ordered_list_open"):
            list_stack.append({"ordered": k == "ordered_list_open", "items": [], "cur": None})
        elif k == "list_item_open":
            list_stack[-1]["cur"] = []
        elif k == "list_item_close":
            ls = list_stack[-1]
            ls["items"].append(ListItem(ls["cur"] or [Spacer(1, 1)]))
            ls["cur"] = None
        elif k in ("bullet_list_close", "ordered_list_close"):
            ls = list_stack.pop()
            lf = ListFlowable(
                ls["items"],
                bulletType="1" if ls["ordered"] else "bullet",
                bulletFontName=SANS,
                bulletFontSize=8.5,
                leftIndent=14,
                start=1 if ls["ordered"] else None,
            )
            (list_stack[-1]["cur"] if list_stack else flow).append(lf)
        elif k == "blockquote_open":
            quote += 1
        elif k == "blockquote_close":
            quote -= 1
        elif k == "hr":
            flow.append(HRFlowable(width="100%", color=colors.HexColor("#c9d2dc"), spaceBefore=6, spaceAfter=6))
        i += 1
    return flow


# ----------------------------------------------------------------------------- blocks -> flowables


def _table(headers: list[str], rows: list[list], st: dict[str, ParagraphStyle], width: float) -> Table:
    data = [[Paragraph(esc(h), st["head"]) for h in headers]]
    for row in rows:
        cells = []
        for c in row:
            if isinstance(c, Cell) and c.cls in SEV_COLORS:
                cells.append(Paragraph(f'<font color="{SEV_COLORS[c.cls]}"><b>{esc(c.text)}</b></font>', st["cell"]))
            else:
                cells.append(Paragraph(esc(c.text if isinstance(c, Cell) else c), st["cell"]))
        data.append(cells)
    n = max(len(headers), 1)
    tbl = Table(data, colWidths=[width / n] * n, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f0f3f6")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#c9d2dc")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return tbl


def to_pdf(blocks: list[Block], title: str, author: str = "") -> bytes:
    st = _styles()
    buf = io.BytesIO()
    margin = 18 * mm
    width = A4[0] - 2 * margin
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=clean(title),
        author=clean(author),
        creator="ReportX",
        invariant=1,  # stable output for identical input (no creation timestamp / random id)
    )
    flow: list = []
    for block in blocks:
        kind = block[0]
        if kind == "title":
            flow.append(Paragraph(esc(block[1]), st["title"]))
        elif kind == "h":
            level = min(max(block[1], 2), 4)
            flow.append(Paragraph(esc(block[2]), st[f"h{level}"]))
        elif kind == "md":
            flow.extend(_markdown_flowables(block[1], st))
        elif kind == "p":
            flow.append(Paragraph(esc(block[1]), st["body"]))
        elif kind == "kv":
            rows = [[Paragraph(f"<b>{esc(k)}</b>", st["cell"]), Paragraph(esc(v), st["cell"])] for k, v in block[1]]
            tbl = Table(rows, colWidths=[width * 0.28, width * 0.72])
            tbl.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f6f8fa")), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
            flow += [tbl, Spacer(1, 8)]
        elif kind == "list":
            flow.append(ListFlowable([ListItem(Paragraph(esc(i), st["body"])) for i in block[1]], bulletType="bullet", leftIndent=14, bulletFontName=SANS, bulletFontSize=8.5))
        elif kind == "table":
            flow += [_table(block[1], block[2], st, width), Spacer(1, 8)]

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont(SANS, 8)
        canvas.setFillColor(colors.HexColor("#667788"))
        canvas.drawString(margin, 10 * mm, clean(title)[:90])
        canvas.drawRightString(A4[0] - margin, 10 * mm, f"Page {d.page}")
        canvas.restoreState()

    doc.build(flow, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


__all__ = ["to_pdf", "clean"]
