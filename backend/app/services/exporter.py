"""Export approved and revised research proposals as Markdown (.md), Word (.docx), or PDF (.pdf)."""

from __future__ import annotations

import io
import re
import textwrap
from datetime import datetime, timezone
from typing import Optional

from app.models.schemas import ReviewSession

MIME_TYPES = {
    "md": "text/markdown; charset=utf-8",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
}

_UNICODE_REPLACEMENTS: list[tuple[str, str]] = [
    ("→", "->"),
    ("←", "<-"),
    ("↔", "<->"),
    ("⇒", "=>"),
    ("±", "+/-"),
    ("π", "pi"),
    ("Π", "Pi"),
    ("α", "alpha"),
    ("β", "beta"),
    ("γ", "gamma"),
    ("Δ", "Delta"),
    ("δ", "delta"),
    ("σ", "sigma"),
    ("μ", "u"),
    ("—", "--"),
    ("–", "-"),
    ("−", "-"),
    ("“", '"'),
    ("”", '"'),
    ("‘", "'"),
    ("’", "'"),
    ("•", "-"),
    ("·", "|"),
    ("≤", "<="),
    ("≥", ">="),
    ("≠", "!="),
    ("≈", "~="),
    ("×", "x"),
    ("°", " deg"),
    ("…", "..."),
    ("\u00a0", " "),
]


def safe_filename_slug(title: str) -> str:
    """Create a filesystem- and HTTP-header-safe filename slug."""
    normalized = normalize_pdf_text(title or "").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", normalized).strip("-")
    if not slug:
        return "reviewx-proposal"
    return slug[:72].rstrip("-") or "reviewx-proposal"


def normalize_pdf_text(text: str) -> str:
    """Normalize Unicode symbols to safe Latin-1 / ASCII characters for PDF fonts."""
    out = text or ""
    for src, dst in _UNICODE_REPLACEMENTS:
        out = out.replace(src, dst)
    # Strip markdown bold/code wrappers lightly while preserving structure
    return out.encode("latin-1", errors="replace").decode("latin-1")


def _strip_inline_md(text: str) -> str:
    """Strip basic Markdown inline formatting markers for plain text rendering."""
    cleaned = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    cleaned = re.sub(r"__(.+?)__", r"\1", cleaned)
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    return cleaned


def _verdict_status_label(score: int) -> str:
    if score >= 80:
        return "APPROVED / SUBMISSION READY"
    if score >= 68:
        return "CONDITIONAL — MINOR REVISIONS"
    return "REVISIONS REQUIRED"


def _build_markdown_appendix(session: ReviewSession) -> str:
    verdict = session.verdict
    if verdict is None:
        return ""
    dims = verdict.dimension_scores
    status = _verdict_status_label(verdict.readiness_score)
    lines = [
        "\n---",
        "\n## ReviewX AI — Review Chair Approval & Readiness Appendix",
        f"- **Approval Status**: {status}",
        f"- **Readiness Score**: {verdict.readiness_score}/100 (Version v{session.version})",
    ]
    if session.delta:
        sign = "+" if session.delta.score_delta >= 0 else ""
        lines.append(
            f"- **Before/After Revision Delta**: {session.delta.previous_score}/100 -> "
            f"{session.delta.current_score}/100 ({sign}{session.delta.score_delta} pts from v{session.delta.previous_version})"
        )
    lines.extend(
        [
            "",
            "### Dimension Scores",
            "| Dimension | Score |",
            "| :--- | :---: |",
            f"| Scientific Rigor | {dims.scientific}/100 |",
            f"| Evidence Grounding | {dims.evidence}/100 |",
            f"| Risk & Red-Team | {dims.risk}/100 |",
            f"| Innovation | {dims.innovation}/100 |",
            "",
            "### Executive Synthesis",
            verdict.executive_summary,
        ]
    )
    if verdict.consensus_points:
        lines.append("\n### Panel Consensus Points")
        for pt in verdict.consensus_points:
            lines.append(f"- {pt}")
    if verdict.unresolved_risks:
        lines.append("\n### Remaining Monitoring / Open Risks")
        for r in verdict.unresolved_risks:
            lines.append(f"- {r}")
    return "\n".join(lines) + "\n"


def export_markdown(
    title: str,
    content: str,
    session: Optional[ReviewSession] = None,
    include_review_appendix: bool = True,
) -> bytes:
    """Export proposal (and optional Review Chair appendix) as clean UTF-8 Markdown."""
    body = content.strip()
    if not body.lstrip().startswith("# "):
        body = f"# {title.strip()}\n\n{body}"
    if include_review_appendix and session and session.verdict:
        body = f"{body}\n{_build_markdown_appendix(session)}"
    return (body.rstrip() + "\n").encode("utf-8")


def _add_inline_runs(paragraph, text: str) -> None:
    """Add runs to a python-docx paragraph supporting **bold** and `code` spans."""
    tokens = re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text)
    for tok in tokens:
        if not tok:
            continue
        if tok.startswith("**") and tok.endswith("**") and len(tok) > 4:
            run = paragraph.add_run(tok[2:-2])
            run.bold = True
        elif tok.startswith("`") and tok.endswith("`") and len(tok) > 2:
            run = paragraph.add_run(tok[1:-1])
            run.font.name = "Courier New"
        else:
            paragraph.add_run(tok)


def export_docx(
    title: str,
    content: str,
    session: Optional[ReviewSession] = None,
    include_review_appendix: bool = True,
) -> bytes:
    """Export proposal (and optional Review Chair approval appendix) as a formatted .docx."""
    from docx import Document  # type: ignore
    from docx.shared import Pt, RGBColor  # type: ignore

    doc = Document()
    doc.core_properties.title = title.strip()
    doc.core_properties.author = "ReviewX AI"

    # Title & subtitle banner
    heading = doc.add_heading(title.strip(), level=0)
    if heading.runs:
        heading.runs[0].font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    meta_para = doc.add_paragraph()
    meta_run = meta_para.add_run(f"Prepared with ReviewX AI · Multi-Agent Research Quality Assurance · {stamp}")
    meta_run.italic = True
    meta_run.font.size = Pt(9.5)
    meta_run.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

    # Approval / Readiness callout table if session verdict exists
    if include_review_appendix and session and session.verdict:
        v = session.verdict
        d = v.dimension_scores
        status = _verdict_status_label(v.readiness_score)
        table = doc.add_table(rows=2, cols=5)
        try:
            table.style = "Table Grid"
        except Exception:
            pass
        headers = ["Status", "Readiness", "Scientific", "Evidence", "Risk / Innovation"]
        delta_str = ""
        if session.delta:
            sign = "+" if session.delta.score_delta >= 0 else ""
            delta_str = f" ({sign}{session.delta.score_delta})"
        values = [
            f"{status} (v{session.version})",
            f"{v.readiness_score}/100{delta_str}",
            f"{d.scientific}/100",
            f"{d.evidence}/100",
            f"{d.risk}/100 · {d.innovation}/100",
        ]
        for idx, text in enumerate(headers):
            cell_p = table.rows[0].cells[idx].paragraphs[0]
            r = cell_p.add_run(text)
            r.bold = True
            r.font.size = Pt(9)
        for idx, text in enumerate(values):
            cell_p = table.rows[1].cells[idx].paragraphs[0]
            r = cell_p.add_run(text)
            r.font.size = Pt(9)
        doc.add_paragraph("")

    # Parse proposal markdown lines into DOCX elements
    skipped_first_h1 = False
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("# "):
            h_text = line[2:].strip()
            if not skipped_first_h1 and h_text.lower() == title.strip().lower():
                skipped_first_h1 = True
                continue
            doc.add_heading(_strip_inline_md(h_text), level=1)
        elif line.startswith("## "):
            doc.add_heading(_strip_inline_md(line[3:].strip()), level=2)
        elif line.startswith("### "):
            doc.add_heading(_strip_inline_md(line[4:].strip()), level=3)
        elif re.match(r"^[-*•]\s+", line):
            bullet_text = re.sub(r"^[-*•]\s+", "", line)
            p = doc.add_paragraph(style="List Bullet")
            _add_inline_runs(p, bullet_text)
        elif re.match(r"^\d+\.\s+", line):
            num_text = re.sub(r"^\d+\.\s+", "", line)
            p = doc.add_paragraph(style="List Number")
            _add_inline_runs(p, num_text)
        elif line == "---":
            continue
        else:
            p = doc.add_paragraph()
            _add_inline_runs(p, line)

    # Review Chair Appendix
    if include_review_appendix and session and session.verdict:
        v = session.verdict
        doc.add_heading("ReviewX AI — Review Chair Approval Summary", level=1)
        p_sum = doc.add_paragraph()
        _add_inline_runs(p_sum, v.executive_summary)

        if v.consensus_points:
            doc.add_heading("Panel Consensus Points", level=2)
            for pt in v.consensus_points:
                p = doc.add_paragraph(style="List Bullet")
                _add_inline_runs(p, pt)

        if v.unresolved_risks:
            doc.add_heading("Remaining Monitoring / Open Risks", level=2)
            for r in v.unresolved_risks:
                p = doc.add_paragraph(style="List Bullet")
                _add_inline_runs(p, r)

        if v.prioritized_revisions:
            doc.add_heading("Prioritized Revision Log", level=2)
            for rev in v.prioritized_revisions:
                p = doc.add_paragraph(style="List Bullet")
                _add_inline_runs(p, f"**[{rev.priority}] {rev.title}** ({rev.target_section}): {rev.rationale}")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _fallback_pure_python_pdf(
    title: str,
    content: str,
    session: Optional[ReviewSession] = None,
    include_review_appendix: bool = True,
) -> bytes:
    """Standards-compliant pure-Python PDF 1.4 builder used if fpdf2 is unavailable locally."""

    def _pdf_escape(s: str) -> str:
        safe = normalize_pdf_text(s)
        return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    lines: list[tuple[str, str]] = [("H1", title.strip())]
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines.append(("META", f"ReviewX AI | Final Proposal Export | {stamp}"))

    if include_review_appendix and session and session.verdict:
        v = session.verdict
        d = v.dimension_scores
        status = _verdict_status_label(v.readiness_score)
        delta_txt = ""
        if session.delta:
            sign = "+" if session.delta.score_delta >= 0 else ""
            delta_txt = f" ({sign}{session.delta.score_delta} pts vs v{session.delta.previous_version})"
        lines.append(("H2", f"Review Chair Verdict: {status} -- {v.readiness_score}/100{delta_txt}"))
        lines.append(
            (
                "BODY",
                f"Dimensions: Scientific {d.scientific}/100 | Evidence {d.evidence}/100 | Risk {d.risk}/100 | Innovation {d.innovation}/100",
            )
        )

    for raw in content.splitlines():
        s = _strip_inline_md(raw.strip())
        if not s or s == "---":
            lines.append(("GAP", ""))
        elif s.startswith("### "):
            lines.append(("H3", s[4:].strip()))
        elif s.startswith("## "):
            lines.append(("H2", s[3:].strip()))
        elif s.startswith("# "):
            h = s[2:].strip()
            if h.lower() != title.strip().lower():
                lines.append(("H1", h))
        else:
            lines.append(("BODY", s))

    if include_review_appendix and session and session.verdict:
        v = session.verdict
        lines.append(("GAP", ""))
        lines.append(("H2", "ReviewX AI -- Review Chair Approval Appendix"))
        lines.append(("BODY", v.executive_summary))
        for pt in v.consensus_points:
            lines.append(("BODY", f"- Consensus: {pt}"))
        for r in v.unresolved_risks:
            lines.append(("BODY", f"- Open Risk: {r}"))

    # Paginate into 612x792 Letter pages
    pages_ops: list[list[str]] = []
    current_ops: list[str] = []
    y = 740

    def _new_page() -> None:
        nonlocal current_ops, y
        if current_ops:
            pages_ops.append(current_ops)
        current_ops = []
        y = 740

    for kind, text in lines:
        if kind == "GAP":
            y -= 8
            if y < 60:
                _new_page()
            continue
        if kind == "H1":
            font, size, wrap_w, step = "F2", 14, 72, 18
        elif kind == "H2":
            font, size, wrap_w, step = "F2", 11.5, 82, 15
        elif kind == "H3":
            font, size, wrap_w, step = "F2", 10.5, 86, 14
        elif kind == "META":
            font, size, wrap_w, step = "F1", 8.5, 96, 12
        else:
            font, size, wrap_w, step = "F1", 10, 88, 13.5

        wrapped = textwrap.wrap(normalize_pdf_text(text), width=wrap_w) or [""]
        for wline in wrapped:
            if y < 60:
                _new_page()
            current_ops.append(f"BT /{font} {size} Tf 50 {y:.1f} Td ({_pdf_escape(wline)}) Tj ET")
            y -= step
        if kind in ("H1", "H2"):
            y -= 3

    if current_ops or not pages_ops:
        pages_ops.append(current_ops)

    # Assemble PDF objects
    objects: list[bytes] = []
    # Obj 1: Catalog, Obj 2: Pages, Obj 3: F1 Helvetica, Obj 4: F2 Helvetica-Bold
    page_obj_ids = [5 + i * 2 for i in range(len(pages_ops))]
    kids = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages_ops)} >>".encode("ascii"))
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    for idx, ops in enumerate(pages_ops):
        content_id = 6 + idx * 2
        footer = f"BT /F1 8 Tf 50 32 Td (ReviewX AI -- Page {idx + 1} of {len(pages_ops)}) Tj ET"
        stream_data = ("\n".join(ops + [footer]) + "\n").encode("latin-1", errors="replace")
        page_dict = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_id} 0 R >>"
        ).encode("ascii")
        stream_obj = (
            f"<< /Length {len(stream_data)} >>\nstream\n".encode("ascii")
            + stream_data
            + b"endstream"
        )
        objects.append(page_dict)
        objects.append(stream_obj)

    out = io.BytesIO()
    out.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for obj_num, obj_body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{obj_num} 0 obj\n".encode("ascii"))
        out.write(obj_body)
        out.write(b"\nendobj\n")

    xref_pos = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.write(f"{off:010d} 00000 n \n".encode("ascii"))
    out.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return out.getvalue()


def export_pdf(
    title: str,
    content: str,
    session: Optional[ReviewSession] = None,
    include_review_appendix: bool = True,
) -> bytes:
    """Export proposal (and optional Review Chair appendix) as a professionally typeset PDF."""
    try:
        from fpdf import FPDF  # type: ignore
    except ImportError:
        return _fallback_pure_python_pdf(title, content, session, include_review_appendix)

    safe_title = normalize_pdf_text(title.strip())

    class ReviewXPDF(FPDF):
        def header(self) -> None:
            if self.page_no() > 1:
                self.set_font("Helvetica", "I", 8)
                self.set_text_color(100, 116, 139)
                self.cell(0, 8, f"ReviewX AI  |  {safe_title[:78]}", align="L", new_x="LMARGIN", new_y="NEXT")
                self.set_draw_color(226, 232, 240)
                self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
                self.ln(4)

        def footer(self) -> None:
            self.set_y(-14)
            self.set_font("Helvetica", "I", 8)
            self.set_text_color(100, 116, 139)
            self.cell(0, 8, f"Generated by ReviewX AI   |   Page {self.page_no()} / {{nb}}", align="C")

    pdf = ReviewXPDF(orientation="P", unit="mm", format="A4")
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.set_margins(18, 18, 18)
    pdf.add_page()

    # Dark executive header block
    pdf.set_fill_color(11, 18, 34)
    pdf.set_text_color(248, 250, 252)
    pdf.set_font("Helvetica", "B", 15)
    pdf.multi_cell(0, 8, safe_title, fill=True, padding=4, new_x="LMARGIN", new_y="NEXT")
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    pdf.set_fill_color(30, 41, 59)
    pdf.set_text_color(148, 163, 184)
    pdf.set_font("Helvetica", "", 8.5)
    pdf.cell(
        0,
        7,
        f"  ReviewX AI  |  Multi-Agent Research Quality Assurance  |  Exported {stamp}",
        fill=True,
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(5)

    # Readiness Summary Callout when verdict exists
    if include_review_appendix and session and session.verdict:
        v = session.verdict
        d = v.dimension_scores
        status = _verdict_status_label(v.readiness_score)
        delta_txt = ""
        if session.delta:
            sign = "+" if session.delta.score_delta >= 0 else ""
            delta_txt = f"  ({sign}{session.delta.score_delta} pts vs v{session.delta.previous_version})"

        pdf.set_fill_color(241, 245, 249)
        pdf.set_draw_color(99, 102, 241)
        pdf.set_text_color(15, 23, 42)
        pdf.set_font("Helvetica", "B", 10.5)
        pdf.multi_cell(
            0,
            6.5,
            normalize_pdf_text(f"Review Chair Readiness: {v.readiness_score}/100{delta_txt}  |  {status} (v{session.version})"),
            border="LTR",
            fill=True,
            padding=(2, 3, 1, 3),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        pdf.set_font("Helvetica", "", 9.5)
        pdf.set_text_color(51, 65, 85)
        pdf.multi_cell(
            0,
            6,
            normalize_pdf_text(
                f"Scientific: {d.scientific}/100   |   Evidence: {d.evidence}/100   |   "
                f"Risk & Red-Team: {d.risk}/100   |   Innovation: {d.innovation}/100"
            ),
            border="LBR",
            fill=True,
            padding=(1, 3, 2, 3),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        pdf.ln(5)

    # Proposal Body
    skipped_first_h1 = False
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line:
            pdf.ln(2.5)
            continue
        if line == "---":
            pdf.set_draw_color(203, 213, 225)
            pdf.line(pdf.l_margin, pdf.get_y() + 1, pdf.w - pdf.r_margin, pdf.get_y() + 1)
            pdf.ln(4)
            continue

        clean = normalize_pdf_text(_strip_inline_md(line))
        if line.startswith("# "):
            h_text = clean[2:].strip()
            if not skipped_first_h1 and h_text.lower() == safe_title.lower():
                skipped_first_h1 = True
                continue
            pdf.set_text_color(15, 23, 42)
            pdf.set_font("Helvetica", "B", 13)
            pdf.ln(2)
            pdf.multi_cell(0, 7, h_text, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1)
        elif line.startswith("## "):
            pdf.set_text_color(30, 41, 59)
            pdf.set_font("Helvetica", "B", 11.5)
            pdf.ln(2)
            pdf.multi_cell(0, 6.5, clean[3:].strip(), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(0.5)
        elif line.startswith("### "):
            pdf.set_text_color(51, 65, 85)
            pdf.set_font("Helvetica", "B", 10.5)
            pdf.ln(1.5)
            pdf.multi_cell(0, 6, clean[4:].strip(), new_x="LMARGIN", new_y="NEXT")
        elif re.match(r"^[-*•]\s+", line):
            bullet_body = re.sub(r"^[-*•]\s+", "", clean)
            pdf.set_text_color(30, 41, 59)
            pdf.set_font("Helvetica", "", 10)
            pdf.set_x(pdf.l_margin + 4)
            pdf.multi_cell(0, 5.5, f"- {bullet_body}", new_x="LMARGIN", new_y="NEXT")
        else:
            pdf.set_text_color(30, 41, 59)
            pdf.set_font("Helvetica", "", 10)
            pdf.multi_cell(0, 5.5, clean, new_x="LMARGIN", new_y="NEXT")

    # Optional Review Chair Appendix
    if include_review_appendix and session and session.verdict:
        v = session.verdict
        pdf.ln(5)
        pdf.set_draw_color(148, 163, 184)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
        pdf.ln(4)

        pdf.set_text_color(15, 23, 42)
        pdf.set_font("Helvetica", "B", 12)
        pdf.multi_cell(0, 7, "ReviewX AI -- Review Chair Approval Summary", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1)

        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Helvetica", "", 10)
        pdf.multi_cell(0, 5.5, normalize_pdf_text(v.executive_summary), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

        if v.consensus_points:
            pdf.set_font("Helvetica", "B", 10.5)
            pdf.multi_cell(0, 6, "Panel Consensus Points", new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 9.5)
            for pt in v.consensus_points:
                pdf.set_x(pdf.l_margin + 4)
                pdf.multi_cell(0, 5.5, f"- {normalize_pdf_text(pt)}", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1.5)

        if v.unresolved_risks:
            pdf.set_font("Helvetica", "B", 10.5)
            pdf.multi_cell(0, 6, "Remaining Monitoring / Open Risks", new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 9.5)
            for risk_item in v.unresolved_risks:
                pdf.set_x(pdf.l_margin + 4)
                pdf.multi_cell(0, 5.5, f"- {normalize_pdf_text(risk_item)}", new_x="LMARGIN", new_y="NEXT")

    return bytes(pdf.output())


def export_proposal(
    title: str,
    content: str,
    fmt: str,
    session: Optional[ReviewSession] = None,
    include_review_appendix: bool = True,
) -> tuple[bytes, str, str]:
    """Generate exported bytes, MIME type, and attachment filename."""
    fmt_clean = (fmt or "pdf").strip().lower()
    if fmt_clean not in MIME_TYPES:
        raise ValueError(f"Unsupported export format '{fmt}'. Expected md, docx, or pdf.")

    slug = safe_filename_slug(title)
    filename = f"{slug}.{fmt_clean}"
    mime_type = MIME_TYPES[fmt_clean]

    if fmt_clean == "md":
        payload = export_markdown(title, content, session=session, include_review_appendix=include_review_appendix)
    elif fmt_clean == "docx":
        payload = export_docx(title, content, session=session, include_review_appendix=include_review_appendix)
    else:
        payload = export_pdf(title, content, session=session, include_review_appendix=include_review_appendix)

    return payload, mime_type, filename
