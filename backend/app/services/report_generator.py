import hashlib
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Circle, Drawing, Line, Polygon, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.core.config import get_settings

# Light, clean, printable palette for PDF evaluation reports
_DARK = colors.HexColor("#111827")
_MUTED = colors.HexColor("#4B5563")
_BORDER = colors.HexColor("#D1D5DB")
_BG_LIGHT = colors.HexColor("#F3F4F6")
_ACCENT_TEAL = colors.HexColor("#0F766E")
_PROCEED = colors.HexColor("#065F46")
_HOLD = colors.HexColor("#92400E")
_REJECT = colors.HexColor("#991B1B")


def _recommendation_color(rec: str) -> colors.Color:
    return {
        "proceed": _PROCEED,
        "hold": _HOLD,
        "reject": _REJECT,
    }.get(rec.lower(), _MUTED)


def _recommendation_label(rec: str) -> str:
    return {
        "proceed": "PROCEED",
        "hold": "HOLD",
        "reject": "REJECT",
        "manual_review": "MANUAL REVIEW REQUIRED",
    }.get(rec.lower(), rec.upper())


def _build_radar_drawing(dimension_scores: dict[str, float]) -> Drawing:
    """Programmatic vector radar chart using ReportLab SpiderChart (no headless browser)."""
    drawing = Drawing(460, 235)
    drawing.add(
        String(
            230,
            218,
            "Skill Dimension Radar (Content Rubric Scores, 0–100)",
            textAnchor="middle",
            fontName="Helvetica-Bold",
            fontSize=10.5,
            fillColor=_DARK,
        )
    )

    items = list(dimension_scores.items())
    if len(items) < 3:
        # SpiderChart requires at least 3 axes to draw a polygon cleanly
        drawing.add(
            String(
                230,
                110,
                "Insufficient scored dimensions to render radar polygon (minimum 3 required).",
                textAnchor="middle",
                fontName="Helvetica",
                fontSize=9,
                fillColor=_MUTED,
            )
        )
        return drawing

    labels = [k[:24] for k, _ in items]
    values = [max(0.0, min(100.0, float(v))) for _, v in items]

    cx, cy = 230.0, 108.0
    radius = 68.0
    n = len(items)
    step = (2.0 * math.pi) / n

    def _pt(idx: int, pct: float) -> tuple[float, float]:
        angle = math.pi / 2.0 - idx * step
        r = radius * (pct / 100.0)
        return (cx + r * math.cos(angle), cy + r * math.sin(angle))

    # Concentric 25/50/75/100 reference polygons
    for level in (100.0, 75.0, 50.0, 25.0):
        pts: list[float] = []
        for i in range(n):
            px, py = _pt(i, level)
            pts.extend([px, py])
        drawing.add(
            Polygon(
                pts,
                strokeColor=_BORDER,
                strokeWidth=0.65 if level == 100.0 else 0.45,
                fillColor=colors.Color(0.95, 0.96, 0.97, alpha=0.45) if level == 100.0 else None,
            )
        )
        lx, ly = _pt(0, level)
        drawing.add(
            String(lx + 4, ly - 2, f"{int(level)}", fontName="Helvetica", fontSize=6.2, fillColor=_MUTED)
        )

    # Spokes and clearly spaced labels outside the 100% ring
    for i, label in enumerate(labels):
        ox, oy = _pt(i, 100.0)
        drawing.add(Line(cx, cy, ox, oy, strokeColor=_BORDER, strokeWidth=0.6))
        lx, ly = _pt(i, 128.0)
        anchor = "middle"
        if lx - cx > 10:
            anchor = "start"
        elif lx - cx < -10:
            anchor = "end"
        drawing.add(
            String(
                lx,
                ly - 3,
                f"{label} ({values[i]:.0f})",
                textAnchor=anchor,
                fontName="Helvetica-Bold",
                fontSize=7.8,
                fillColor=_DARK,
            )
        )

    # Candidate score polygon + vertex dots
    data_pts: list[float] = []
    for i, val in enumerate(values):
        px, py = _pt(i, val)
        data_pts.extend([px, py])
    drawing.add(
        Polygon(
            data_pts,
            strokeColor=_ACCENT_TEAL,
            strokeWidth=2.0,
            fillColor=colors.Color(0.06, 0.46, 0.43, alpha=0.24),
        )
    )
    for i, val in enumerate(values):
        px, py = _pt(i, val)
        drawing.add(Circle(px, py, 2.8, fillColor=_ACCENT_TEAL, strokeColor=colors.white, strokeWidth=0.7))

    return drawing


def generate_candidate_pdf(
    *,
    session_id: str,
    candidate_name: str,
    candidate_email: str,
    applied_role: str,
    interview_title: str,
    overall_score: float | None,
    recommendation: str,
    dimension_scores: dict[str, float],
    responses_data: list[dict[str, Any]],
    output_path: Path | None = None,
) -> tuple[Path, int, str]:
    """
    Generate a light, clean, printable ReportLab PDF evaluation report.
    Returns (file_path, file_size_bytes, sha256_checksum).
    """
    settings = get_settings()
    reports_dir = Path(settings.reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)
    target = output_path or (reports_dir / f"hireiq_report_{session_id}.pdf")
    target.parent.mkdir(parents=True, exist_ok=True)

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TitleStyle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=19,
        textColor=_DARK,
        spaceAfter=4,
    )
    h2_style = ParagraphStyle(
        "H2Style",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12.5,
        textColor=_DARK,
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "BodyStyle",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=9.2,
        leading=13,
        textColor=_DARK,
    )
    muted_style = ParagraphStyle(
        "MutedStyle",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=8.2,
        leading=11,
        textColor=_MUTED,
    )
    transcript_style = ParagraphStyle(
        "TranscriptStyle",
        parent=styles["BodyText"],
        fontName="Courier",
        fontSize=8.0,
        leading=11.5,
        textColor=_DARK,
    )

    doc = SimpleDocTemplate(
        str(target),
        pagesize=letter,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
        title=f"HireIQ Evaluation Report — {candidate_name}",
        author="HireIQ Interview Intelligence Platform",
    )

    story: list[Any] = []
    story.append(Paragraph("HireIQ Candidate Evaluation Report", title_style))
    story.append(
        Paragraph(
            f"Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}  |  Session ID: {escape(session_id)}",
            muted_style,
        )
    )
    story.append(Spacer(1, 10))

    # Candidate summary table
    score_display = f"{overall_score:.1f} / 100" if overall_score is not None else "Pending Manual Review"
    rec_label = _recommendation_label(recommendation)
    rec_color = _recommendation_color(recommendation)

    summary_table = Table(
        [
            [
                "Candidate",
                Paragraph(escape(candidate_name), body_style),
                "Recommendation",
                Paragraph(f"<font color='{rec_color.hexval()}'><b>{rec_label}</b></font>", body_style),
            ],
            [
                "Email",
                Paragraph(escape(candidate_email), body_style),
                "Overall Rubric Score",
                Paragraph(f"<b>{score_display}</b>", body_style),
            ],
            [
                "Role",
                Paragraph(escape(applied_role or interview_title), body_style),
                "Interview",
                Paragraph(escape(interview_title), body_style),
            ],
        ],
        colWidths=[1.05 * inch, 2.4 * inch, 1.5 * inch, 2.25 * inch],
    )
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), _BG_LIGHT),
                ("BACKGROUND", (2, 0), (2, -1), _BG_LIGHT),
                ("TEXTCOLOR", (0, 0), (-1, -1), _DARK),
                ("TEXTCOLOR", (3, 0), (3, 0), rec_color),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTNAME", (3, 0), (3, 1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, _BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(summary_table)
    story.append(Spacer(1, 8))

    # Fairness & Human-in-the-loop disclaimer
    disclaimer = Table(
        [
            [
                Paragraph(
                    "<b>Human Decision & Fairness Notice:</b> Scores and recommendations are computed "
                    "exclusively from substantive answer content against the configured YAML rubric. "
                    "Sentiment polarity and fluency heuristics shown below are <i>informational only</i> "
                    "and never alter scores or recommendations. Raw audio is deleted after transcription. "
                    "A human hiring manager always makes the final hiring decision.",
                    muted_style,
                )
            ]
        ],
        colWidths=[7.2 * inch],
    )
    disclaimer.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), _BG_LIGHT),
                ("BOX", (0, 0), (-1, -1), 0.6, _ACCENT_TEAL),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(disclaimer)
    story.append(Spacer(1, 10))

    # Radar Chart
    story.append(_build_radar_drawing(dimension_scores))
    story.append(Spacer(1, 8))

    # Per-question breakdown
    story.append(Paragraph("Per-Question Breakdown & Verbatim Transcripts", h2_style))

    for idx, item in enumerate(responses_data, start=1):
        prompt = escape(str(item.get("question_prompt", "")))
        qtype = escape(str(item.get("question_type", "general")).upper())
        ev = item.get("evaluation") or {}
        norm = ev.get("normalized_score")
        q_score_str = f"{norm:.1f}/100" if isinstance(norm, (int, float)) else "Manual Review"
        status_str = escape(str(ev.get("validation_status", item.get("status", "pending"))).upper())

        story.append(
            Paragraph(
                f"<b>Q{idx} [{qtype}]</b> — Score: <b>{q_score_str}</b> ({status_str})",
                body_style,
            )
        )
        story.append(Paragraph(f"<i>{prompt}</i>", muted_style))
        story.append(Spacer(1, 4))

        # Criterion table
        c_scores = ev.get("criterion_scores") or []
        if c_scores:
            rows = [["Criterion", "Weight", "Score (0–5)", "Rationale"]]
            for c in c_scores:
                rows.append(
                    [
                        Paragraph(escape(str(c.get("criterion_name") or c.get("criterion_key", ""))), body_style),
                        f"{float(c.get('weight', 0.0)) * 100:.0f}%",
                        f"{float(c.get('score', 0.0)):.1f}",
                        Paragraph(escape(str(c.get("rationale", ""))), body_style),
                    ]
                )
            ct = Table(rows, colWidths=[1.65 * inch, 0.65 * inch, 0.8 * inch, 4.1 * inch])
            ct.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), _BG_LIGHT),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 8.2),
                        ("GRID", (0, 0), (-1, -1), 0.4, _BORDER),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            story.append(ct)
            story.append(Spacer(1, 4))

        if ev.get("summary"):
            story.append(Paragraph(f"<b>Evaluation Summary:</b> {escape(str(ev['summary']))}", body_style))

        # Informational NLP signals clearly labelled
        sentiment = item.get("sentiment_json") or {}
        confidence = item.get("confidence_json") or {}
        keywords = ", ".join(item.get("nlp_keywords") or []) or "None extracted"
        sent_label = sentiment.get("label", "unavailable")
        sent_comp = sentiment.get("compound")
        sent_txt = f"{sent_label} (compound={sent_comp})" if sent_comp is not None else sent_label
        wpm = confidence.get("words_per_minute")
        fillers = confidence.get("filler_count", 0)
        story.append(
            Paragraph(
                f"<b>Informational Signals (do NOT affect score):</b> Keywords: {escape(keywords)} | "
                f"Sentiment: {escape(str(sent_txt))} | Pace: {escape(str(wpm if wpm is not None else 'n/a'))} WPM | "
                f"Fillers: {fillers}",
                muted_style,
            )
        )
        story.append(Spacer(1, 3))

        # Verbatim transcript
        transcript = str(item.get("transcript_text") or "[Transcript unavailable]")
        t_box = Table(
            [[Paragraph(f"<b>Verbatim Transcript:</b><br/>{escape(transcript)}", transcript_style)]],
            colWidths=[7.2 * inch],
        )
        t_box.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FAFAFA")),
                    ("BOX", (0, 0), (-1, -1), 0.4, _BORDER),
                    ("LEFTPADDING", (0, 0), (-1, -1), 7),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(t_box)
        story.append(Spacer(1, 12))

    doc.build(story)
    raw = target.read_bytes()
    checksum = hashlib.sha256(raw).hexdigest()
    return target, len(raw), checksum
