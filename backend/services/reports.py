"""PDF screening report (English) built with ReportLab."""
import io
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image as RLImage
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from services.screening_rules import DURATIONS, HABITS, VIEW_LABELS

TEAL = colors.HexColor("#0f766e")
PRIORITY_TEXT = {
    "high": "HIGH - please visit an oral-health specialist for an in-person examination.",
    "elevated": "ELEVATED - risk habits reported. Regular oral checks and habit cessation support are advised.",
    "routine": "ROUTINE - no high-priority indicator in this screening. Continue regular oral check-ups.",
}


def build_report(user, screening, views, upload_dir):
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f"ORALAMP screening #{screening['id']}")
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Title"], textColor=TEAL, fontSize=20, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], textColor=TEAL, fontSize=13, spaceBefore=10)
    body = ParagraphStyle("body", parent=styles["BodyText"], fontSize=10, leading=14)
    small = ParagraphStyle("small", parent=body, fontSize=8.5, leading=12, textColor=colors.HexColor("#475569"))

    habits = [h for h in screening["habits"].split(",") if h]
    story = [
        Paragraph("ORALAMP Screening Report", h1),
        Paragraph("Oral cancer early screening support - not a diagnosis", small),
        Spacer(1, 6),
    ]

    info = [
        ["Name", user["full_name"]],
        ["Report ID", f"#{screening['id']}"],
        ["Date", str(screening["created_at"])],
        ["Lesion duration", DURATIONS.get(screening["lesion_duration"], screening["lesion_duration"])],
        ["Risk habits", ", ".join(HABITS.get(h, h) for h in habits) or "-"],
        ["Screening priority", screening["priority"].upper()],
    ]
    t = Table(info, colWidths=[45 * mm, 125 * mm])
    t.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#334155")),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story += [t, Spacer(1, 8)]

    story.append(Paragraph("Screening priority", h2))
    story.append(Paragraph(PRIORITY_TEXT.get(screening["priority"], ""), body))
    story.append(Paragraph(
        "Priority rule: any per-view model flag or a lesion reported for more than three weeks gives HIGH "
        "priority; reported risk habits without those indicators give ELEVATED priority. This is a "
        "transparent rule, not a validated risk score.", small))

    story.append(Paragraph("Per-view model results", h2))
    rows = [["", "View", "Classifier score", "Model flag"]]
    for v in views:
        thumb = ""
        path = Path(upload_dir) / v["image_path"]
        if path.exists():
            try:
                thumb = RLImage(str(path), width=18 * mm, height=18 * mm, kind="proportional")
            except Exception:
                thumb = ""
        rows.append([
            thumb,
            VIEW_LABELS.get(v["view_key"], v["view_key"]),
            f"{float(v['classifier_score']):.3f}",
            "FLAGGED" if v["model_flag"] else "not flagged",
        ])
    vt = Table(rows, colWidths=[22 * mm, 78 * mm, 35 * mm, 35 * mm], repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), TEAL),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
    ]
    for i, v in enumerate(views, start=1):
        if v["model_flag"]:
            style.append(("TEXTCOLOR", (3, i), (3, i), colors.HexColor("#b91c1c")))
            style.append(("FONTNAME", (3, i), (3, i), "Helvetica-Bold"))
    vt.setStyle(TableStyle(style))
    story.append(vt)
    story.append(Paragraph(
        f"A view is flagged when its classifier score is at or above the validation-selected threshold "
        f"({float(screening['classifier_threshold']):.3f}). Scores are model outputs, not probabilities "
        f"of malignancy. Model: {screening['model_name']}.", small))

    story.append(Paragraph("Important", h2))
    story.append(Paragraph(
        "This report comes from an AI screening-support tool. It is not a diagnosis and cannot rule cancer "
        "in or out. Only an in-person examination by a qualified oral-health specialist can decide whether "
        "a biopsy or other tests are needed. If you notice a sore, patch or lump in the mouth that has not "
        "healed within three weeks, see a specialist even if this report shows no flags.", body))

    doc.build(story)
    return buf.getvalue()
