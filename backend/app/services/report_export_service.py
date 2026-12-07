"""
Report Export Service (CSV, Real OOXML Excel .xlsx, and ReportLab PDF).
Zero external dependency required for .xlsx; uses ReportLab for PDF.
"""

from __future__ import annotations

import csv
import io
import zipfile
from datetime import datetime, timezone
from typing import Any, Dict, List
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _col_letter(idx_zero_based: int) -> str:
    """Convert 0-based column index to Excel column letters (A, B, ..., Z, AA, ...)."""
    result = ""
    n = idx_zero_based + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        result = chr(65 + rem) + result
    return result


def build_csv_bytes(columns: List[str], rows: List[Dict[str, Any]], title: str = "Report") -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(columns)
    for r in rows:
        writer.writerow([r.get(c, "") for c in columns])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def build_excel_xlsx_bytes(
    columns: List[str],
    rows: List[Dict[str, Any]],
    sheet_name: str = "Report",
    title: str = "Shopno Jatra Report",
) -> bytes:
    """Build a valid OOXML .xlsx workbook in memory using stdlib zipfile."""
    safe_sheet = (sheet_name or "Report")[:31].replace("/", "-").replace("\\", "-")

    sheet_rows_xml: List[str] = []
    # Title row (row 1)
    sheet_rows_xml.append(
        f'<row r="1"><c r="A1" t="inlineStr" s="1"><is><t>{xml_escape(title)}</t></is></c></row>'
    )
    # Header row (row 2)
    header_cells = []
    for c_idx, col in enumerate(columns):
        ref = f"{_col_letter(c_idx)}2"
        header_cells.append(f'<c r="{ref}" t="inlineStr" s="1"><is><t>{xml_escape(str(col))}</t></is></c>')
    sheet_rows_xml.append(f'<row r="2">{"".join(header_cells)}</row>')

    # Data rows (row 3+)
    for r_idx, row_dict in enumerate(rows, start=3):
        cells = []
        for c_idx, col in enumerate(columns):
            ref = f"{_col_letter(c_idx)}{r_idx}"
            val = row_dict.get(col, "")
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                cells.append(f'<c r="{ref}"><v>{val}</v></c>')
            else:
                text_val = "" if val is None else str(val)
                cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{xml_escape(text_val)}</t></is></c>')
        sheet_rows_xml.append(f'<row r="{r_idx}">{"".join(cells)}</row>')

    worksheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(sheet_rows_xml)}</sheetData>'
        "</worksheet>"
    )

    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="2">'
        '<font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><name val="Calibri"/></font>'
        "</fonts>"
        '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="2">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
        "</cellXfs>"
        "</styleSheet>"
    )

    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        "<sheets>"
        f'<sheet name="{xml_escape(safe_sheet)}" sheetId="1" r:id="rId1"/>'
        "</sheets>"
        "</workbook>"
    )

    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-officedocument.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        "</Types>"
    )

    root_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )

    wb_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        "</Relationships>"
    )

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", root_rels_xml)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels_xml)
        zf.writestr("xl/styles.xml", styles_xml)
        zf.writestr("xl/worksheets/sheet1.xml", worksheet_xml)
    return out.getvalue()


def build_pdf_bytes(
    columns: List[str],
    rows: List[Dict[str, Any]],
    title: str = "Shopno Jatra Executive Report",
    summary: Dict[str, Any] | None = None,
) -> bytes:
    """Build a styled landscape PDF report with ReportLab."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=24,
        rightMargin=24,
        topMargin=24,
        bottomMargin=24,
    )
    styles = getSampleStyleSheet()
    story = [
        Paragraph(f"<b>{xml_escape(title)}</b>", styles["Title"]),
        Paragraph(
            f"Generated at {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} | Rows: {len(rows)}",
            styles["Normal"],
        ),
        Spacer(1, 10),
    ]

    if summary:
        summary_str = " | ".join(f"{k}: {v}" for k, v in list(summary.items())[:8])
        story.append(Paragraph(f"<b>Summary:</b> {xml_escape(summary_str)}", styles["Normal"]))
        story.append(Spacer(1, 10))

    max_cols = columns[:10]
    table_data: List[List[str]] = [[str(c) for c in max_cols]]
    for r in rows[:200]:
        table_data.append([str(r.get(c, ""))[:45] for c in max_cols])

    if len(table_data) == 1:
        table_data.append(["No records matched filters"] + [""] * max(0, len(max_cols) - 1))

    table = Table(table_data, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(table)
    doc.build(story)
    return buf.getvalue()
