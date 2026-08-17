"""PDF and Word (.docx) export for AI Assistant responses (Task C4).

Library choice, documented (per the task's request to explain why):

- **PDF: reportlab, not weasyprint.** weasyprint renders through a real
  browser-grade CSS engine, which needs native GTK/Pango/Cairo libraries
  installed system-wide -- on this project's Windows dev machine that is
  a genuinely painful, version-fragile install, not a plain ``pip
  install``. reportlab is pure Python (plus Pillow for raster images),
  behaves identically across platforms, and is the standard tool for
  exactly this use case: assembling a document from a fixed list of
  Python objects (paragraphs, tables, an image) rather than rendering
  arbitrary HTML/CSS.
- **Word: python-docx**, the de facto standard for generating ``.docx``
  files from Python -- there is no real alternative worth considering for
  this scope.

Per CLAUDE.md standing rule 1 (no AI attribution anywhere): neither
export mentions an LLM, "AI-generated/AI Assistant", or any
provider/model name -- both documents read as a plain analytical report.
"""

from __future__ import annotations

import base64
import io
import re
from dataclasses import dataclass
from datetime import datetime, timezone

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

# Same accent as the dashboard's CATEGORICAL[0] (theme/colors.ts) -- keeps
# the exported document visually consistent with the app it came from.
ACCENT_COLOR_HEX = "#2a78d6"
ACCENT_COLOR_RGB = (0x2A, 0x78, 0xD6)
MUTED_COLOR_RGB = (0x89, 0x87, 0x81)


@dataclass
class ExportPayload:
    """Content for one AI Assistant response export (Task C4)."""

    question: str
    narrative_markdown: str
    chart_image_base64: str | None
    chart_caption: str | None
    dataset_meta: dict
    applied_filters: dict


_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_ATX_HEADER_RE = re.compile(r"^#{1,6}\s+(.*)$")


def _split_bold(text: str) -> list[tuple[str, bool]]:
    """Split a line on ``**bold**`` markers into ``(text, is_bold)`` segments."""
    segments: list[tuple[str, bool]] = []
    pos = 0
    for match in _BOLD_RE.finditer(text):
        if match.start() > pos:
            segments.append((text[pos : match.start()], False))
        segments.append((match.group(1), True))
        pos = match.end()
    if pos < len(text):
        segments.append((text[pos:], False))
    return segments or [(text, False)]


def _parse_markdown_blocks(markdown_text: str) -> list[dict]:
    """Parse the Phase 3 narrative's constrained Markdown into blocks.

    Handles exactly what ``llm.prompts.build_formatting_system_prompt``
    actually produces: plain paragraphs, ``**bold**`` spans, and pipe
    tables with a header + separator row. Deliberately not a general
    Markdown parser -- there is no need for one given what the LLM is
    instructed to (and, per the B5 benchmark, reliably does) produce.

    Args:
        markdown_text: The narrative answer's Markdown text.

    Returns:
        A list of ``{"type": "paragraph", "text": str}`` or
        ``{"type": "table", "header": [...], "rows": [[...], ...]}`` blocks.
    """
    blocks: list[dict] = []
    lines = (markdown_text or "").strip().splitlines()
    paragraph_lines: list[str] = []

    def flush_paragraph() -> None:
        if paragraph_lines:
            blocks.append({"type": "paragraph", "text": " ".join(paragraph_lines).strip()})
            paragraph_lines.clear()

    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            flush_paragraph()
            i += 1
            continue
        header_match = _ATX_HEADER_RE.match(line)
        if header_match:
            # The Phase 3 prompt says "no headers," but the model doesn't
            # always comply (documented B5 non-determinism) -- render as
            # bold rather than showing the literal "###" characters.
            flush_paragraph()
            blocks.append({"type": "paragraph", "text": f"**{header_match.group(1)}**"})
            i += 1
            continue
        if line.startswith("|"):
            flush_paragraph()
            table_lines = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_lines.append(lines[i].strip())
                i += 1
            rows = [[cell.strip() for cell in row.strip("|").split("|")] for row in table_lines]
            # Drop the Markdown separator row (e.g. "---|---|---").
            rows = [row for row in rows if not all(set(cell) <= {"-", ":", ""} for cell in row)]
            if rows:
                blocks.append({"type": "table", "header": rows[0], "rows": rows[1:]})
            continue
        paragraph_lines.append(line)
        i += 1

    flush_paragraph()
    return blocks


def _decode_chart_image(chart_image_base64: str | None) -> bytes | None:
    """Decode a ``data:image/png;base64,...`` URI (or bare base64) into raw bytes."""
    if not chart_image_base64:
        return None
    _, _, data = chart_image_base64.partition(",")
    raw = data if data else chart_image_base64
    return base64.b64decode(raw)


def _filter_summary_lines(filters: dict) -> list[str]:
    """Render the applied filter state as short human-readable lines."""
    lines = [f"Years: {filters.get('yearMin', '?')}–{filters.get('yearMax', '?')}"]
    if filters.get("regions"):
        lines.append(f"Regions: {', '.join(filters['regions'])}")
    if filters.get("countries"):
        lines.append(f"Countries: {', '.join(filters['countries'])}")
    return lines


def build_pdf(payload: ExportPayload) -> bytes:
    """Render an ``ExportPayload`` as a formatted PDF (Task C4).

    Args:
        payload: The question, narrative, chart image, and context to include.

    Returns:
        The PDF file's raw bytes.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=LETTER, topMargin=0.75 * inch, bottomMargin=0.75 * inch)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TitleAccent", parent=styles["Heading1"], textColor=colors.HexColor(ACCENT_COLOR_HEX))
    heading_style = ParagraphStyle(
        "HeadingAccent", parent=styles["Heading2"], textColor=colors.HexColor(ACCENT_COLOR_HEX), spaceBefore=14
    )
    body_style = styles["BodyText"]
    caption_style = ParagraphStyle("Caption", parent=styles["Italic"], textColor=colors.grey, fontSize=9)
    meta_style = ParagraphStyle("Meta", parent=styles["Normal"], textColor=colors.grey, fontSize=9)

    story = [
        Paragraph("World Happiness Report — Analysis", title_style),
        Paragraph(datetime.now(timezone.utc).strftime("Generated %Y-%m-%d %H:%M UTC"), meta_style),
        Spacer(1, 12),
        Paragraph("Question", heading_style),
        Paragraph(payload.question, body_style),
    ]

    chart_bytes = _decode_chart_image(payload.chart_image_base64)
    if chart_bytes:
        story.append(Spacer(1, 10))
        story.append(Image(io.BytesIO(chart_bytes), width=6.2 * inch, height=6.2 * inch * 0.55))
        if payload.chart_caption:
            story.append(Paragraph(payload.chart_caption, caption_style))

    story.append(Paragraph("Answer", heading_style))
    for block in _parse_markdown_blocks(payload.narrative_markdown):
        if block["type"] == "paragraph":
            html = "".join(f"<b>{seg}</b>" if bold else seg for seg, bold in _split_bold(block["text"]))
            story.append(Paragraph(html, body_style))
            story.append(Spacer(1, 6))
        elif block["type"] == "table":
            table = Table([block["header"], *block["rows"]], hAlign="LEFT")
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(ACCENT_COLOR_HEX)),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e1e0d9")),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f9f9f7")]),
                    ]
                )
            )
            story.append(table)
            story.append(Spacer(1, 8))

    story.append(Paragraph("Dataset & Filters", heading_style))
    meta = payload.dataset_meta
    story.append(
        Paragraph(
            f"World Happiness Report, {meta.get('year_min', '?')}–{meta.get('year_max', '?')} "
            f"&middot; {meta.get('row_count', '?')} country-year observations.",
            body_style,
        )
    )
    story.append(Paragraph(" &nbsp;|&nbsp; ".join(_filter_summary_lines(payload.applied_filters)), body_style))

    doc.build(story)
    return buffer.getvalue()


def build_docx(payload: ExportPayload) -> bytes:
    """Render an ``ExportPayload`` as a formatted Word document (Task C4).

    Args:
        payload: The question, narrative, chart image, and context to include.

    Returns:
        The ``.docx`` file's raw bytes.
    """
    document = Document()

    title = document.add_heading("World Happiness Report — Analysis", level=1)
    for run in title.runs:
        run.font.color.rgb = RGBColor(*ACCENT_COLOR_RGB)

    meta_p = document.add_paragraph(datetime.now(timezone.utc).strftime("Generated %Y-%m-%d %H:%M UTC"))
    meta_p.runs[0].font.size = Pt(9)
    meta_p.runs[0].font.color.rgb = RGBColor(*MUTED_COLOR_RGB)

    document.add_heading("Question", level=2)
    document.add_paragraph(payload.question)

    chart_bytes = _decode_chart_image(payload.chart_image_base64)
    if chart_bytes:
        document.add_picture(io.BytesIO(chart_bytes), width=Inches(6))
        if payload.chart_caption:
            caption_p = document.add_paragraph(payload.chart_caption)
            caption_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            caption_run = caption_p.runs[0]
            caption_run.italic = True
            caption_run.font.size = Pt(9)

    document.add_heading("Answer", level=2)
    for block in _parse_markdown_blocks(payload.narrative_markdown):
        if block["type"] == "paragraph":
            p = document.add_paragraph()
            for text, bold in _split_bold(block["text"]):
                run = p.add_run(text)
                run.bold = bold
        elif block["type"] == "table":
            rows = [block["header"], *block["rows"]]
            table = document.add_table(rows=len(rows), cols=len(block["header"]))
            table.style = "Light Grid Accent 1"
            for r, row in enumerate(rows):
                for c, cell in enumerate(row):
                    table.cell(r, c).text = cell

    document.add_heading("Dataset & Filters", level=2)
    meta = payload.dataset_meta
    document.add_paragraph(
        f"World Happiness Report, {meta.get('year_min', '?')}–{meta.get('year_max', '?')} "
        f"· {meta.get('row_count', '?')} country-year observations."
    )
    document.add_paragraph(" | ".join(_filter_summary_lines(payload.applied_filters)))

    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
