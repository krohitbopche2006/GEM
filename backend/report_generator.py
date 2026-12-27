from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from backend.config import REPORT_DIR

GEM_NAVY = colors.HexColor("#0b3c5d")
PASS_GREEN = colors.HexColor("#065f46")
WARN_AMBER = colors.HexColor("#92400e")
FAIL_RED = colors.HexColor("#991b1b")
LIGHT_BG = colors.HexColor("#f1f5f9")


def generate_tec_audit_pdf(tender: Dict[str, Any], bids: List[Dict[str, Any]]) -> Path:
    safe_bid_no = tender["bid_number"].replace("/", "_")
    out_path = REPORT_DIR / f"TEC_Audit_Report_{safe_bid_no}.pdf"

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=0.55 * inch,
        rightMargin=0.55 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("GemTitle", parent=styles["Title"], textColor=GEM_NAVY, fontSize=16, spaceAfter=4)
    sub_style = ParagraphStyle("GemSub", parent=styles["Normal"], textColor=colors.HexColor("#475569"), fontSize=9, spaceAfter=10)
    h2_style = ParagraphStyle("GemH2", parent=styles["Heading2"], textColor=GEM_NAVY, fontSize=11, spaceBefore=10, spaceAfter=4)
    cell_style = ParagraphStyle("Cell", parent=styles["Normal"], fontSize=8, leading=10)
    small_style = ParagraphStyle("Small", parent=styles["Normal"], fontSize=7.5, leading=9.5, textColor=colors.HexColor("#334155"))

    story = []
    story.append(Paragraph("GOVERNMENT e-MARKETPLACE (GeM) — AI COMPLIANCE AUDIT REPORT", title_style))
    story.append(
        Paragraph(
            f"Technical Evaluation Committee (TEC) Minutes &bull; Generated: {datetime.now().strftime('%d-%b-%Y %H:%M IST')} "
            f"&bull; Integrated Bid Compliance Verification Platform (Group No. 10, OIST)",
            sub_style,
        )
    )

    meta_data = [
        ["Bid Number:", tender["bid_number"], "Closing Date:", tender["closing_date"]],
        ["Category:", tender.get("category", "IT & HPC"), "Est. Value:", f"INR {tender.get('estimated_value_cr', 0):.2f} Cr"],
        ["Min Turnover:", f"INR {tender['min_turnover_req']:.2f} Cr", "Min MII Local:", f"{tender['mii_local_percent']:.0f}% (Class-I)"],
        ["Min CPU/RAM:", f"{tender['min_cores']} Cores / {tender['min_ram_gb']}GB", "Financial Stage:", "UNLOCKED" if tender.get("financial_unlocked") else "SEALED"],
    ]
    meta_tbl = Table(meta_data, colWidths=[1.15 * inch, 2.35 * inch, 1.15 * inch, 2.35 * inch])
    meta_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), LIGHT_BG),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("TEXTCOLOR", (0, 0), (-1, -1), GEM_NAVY),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(meta_tbl)
    story.append(Spacer(1, 6))
    story.append(Paragraph(f"<b>Tender Description:</b> {tender['title']}", cell_style))
    story.append(Spacer(1, 10))

    story.append(Paragraph("1. Executive Summary of Evaluated Bidders", h2_style))
    sum_rows = [["Bidder Name", "Turnover", "MII Status", "AI Score", "Decision", "Audit Hash"]]
    for b in bids:
        sum_rows.append(
            [
                Paragraph(f"<b>{b['vendor_name']}</b><br/><font size='7'>{b['bid_ref_no']}</font>", cell_style),
                Paragraph(b["turnover_summary"], cell_style),
                Paragraph(b["mii_summary"], cell_style),
                f"{b['overall_ai_score']:.1f}%",
                b["qualification_status"],
                Paragraph(f"<font size='6.5'>{b['audit_hash']}</font>", cell_style),
            ]
        )
    sum_tbl = Table(sum_rows, colWidths=[2.15 * inch, 0.95 * inch, 1.05 * inch, 0.7 * inch, 0.95 * inch, 1.2 * inch])
    style_cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), GEM_NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 4.5),
    ]
    for idx, b in enumerate(bids, start=1):
        col = PASS_GREEN if b["qualification_status"] == "QUALIFIED" else WARN_AMBER if b["qualification_status"] == "CONDITIONAL" else FAIL_RED
        style_cmds.append(("TEXTCOLOR", (4, idx), (4, idx), col))
        style_cmds.append(("FONTNAME", (4, idx), (4, idx), "Helvetica-Bold"))
    sum_tbl.setStyle(TableStyle(style_cmds))
    story.append(sum_tbl)
    story.append(Spacer(1, 10))

    story.append(Paragraph("2. Clause-by-Clause Verification & Red Flag Evidence", h2_style))
    for b in bids:
        story.append(
            Paragraph(
                f"<b>{b['vendor_name']}</b> &mdash; Score: <b>{b['overall_ai_score']:.1f}%</b> "
                f"(FIN: {b['fin_score']}%, TECH: {b['tech_score']}%, STAT: {b['stat_score']}%) &mdash; "
                f"Status: <b>{b['qualification_status']}</b> &bull; Officer Action: {b.get('officer_decision', 'PENDING')}",
                ParagraphStyle("VendorHdr", parent=styles["Normal"], fontSize=9, textColor=GEM_NAVY, spaceBefore=7, spaceAfter=3),
            )
        )
        c_rows = [["Clause", "Submitted Evidence", "Status", "PDF Page Proof"]]
        for c in b.get("clauses", []):
            ev = c["submitted_value"]
            if c.get("red_flag"):
                ev += f"<br/><font color='#991b1b'><b>Flag:</b> {c['red_flag']}</font>"
            c_rows.append(
                [
                    Paragraph(f"<b>{c['clause_name']}</b>", small_style),
                    Paragraph(ev, small_style),
                    c["ai_status"],
                    Paragraph(c["page_reference"], small_style),
                ]
            )
        ctbl = Table(c_rows, colWidths=[1.65 * inch, 3.1 * inch, 0.9 * inch, 1.35 * inch])
        ctbl_style = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("PADDING", (0, 0), (-1, -1), 3.5),
        ]
        for r_i, c in enumerate(b.get("clauses", []), start=1):
            sc = PASS_GREEN if c["ai_status"] == "COMPLIANT" else WARN_AMBER if c["ai_status"] == "PARTIAL" else FAIL_RED
            ctbl_style.append(("TEXTCOLOR", (2, r_i), (2, r_i), sc))
            ctbl_style.append(("FONTNAME", (2, r_i), (2, r_i), "Helvetica-Bold"))
        ctbl.setStyle(TableStyle(ctbl_style))
        story.append(ctbl)

    story.append(Spacer(1, 14))
    story.append(
        Paragraph(
            "<i>Disclaimer: Prototype built for academic demonstration based on GeM GTC 2024, GFR 2017 (Rules 144 & 149), "
            "and DPIIT PPP-MII Order 2020. Final procurement decisions remain with the authorized Technical Evaluation Committee (TEC).</i>",
            small_style,
        )
    )

    doc.build(story)
    return out_path
