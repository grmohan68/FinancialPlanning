#!/usr/bin/env python3
"""Build a Word (.docx) security assessment report from a findings JSON file.

Usage: python3 build_security_report.py <findings.json> <output_dir>

Used by the security-scanner agent (.claude/agents/security-scanner.md).
Requires python-docx (pip install python-docx).
"""
import json
import sys
from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

SEVERITIES = ["Critical", "High", "Medium", "Low", "Informational"]
SEV_COLOR = {
    "Critical": "7A0916",
    "High": "C0392B",
    "Medium": "D68910",
    "Low": "2471A3",
    "Informational": "5D6D7E",
}
INK = RGBColor(0x1E, 0x2A, 0x4A)


def shade(cell, hex_color):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def cell_text(cell, text, bold=False, white=False):
    cell.text = ""
    run = cell.paragraphs[0].add_run(str(text))
    run.bold = bold
    if white:
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)


def norm_sev(value):
    v = str(value or "").strip().capitalize()
    if v in ("Info", "Informational"):
        return "Informational"
    return v if v in SEVERITIES else "Informational"


def bullets(doc, items):
    for item in items or []:
        doc.add_paragraph(str(item), style="List Bullet")


def build(data, out_dir):
    findings = sorted(
        data.get("findings") or [],
        key=lambda f: SEVERITIES.index(norm_sev(f.get("severity"))),
    )
    report_date = str(data.get("date") or date.today().isoformat())

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    for name in ("Heading 1", "Heading 2", "Heading 3", "Title"):
        doc.styles[name].font.color.rgb = INK

    # Title block
    doc.add_paragraph(data.get("title") or "Security Assessment Report", style="Title")
    meta = doc.add_table(rows=0, cols=2)
    meta.style = "Light List"
    for label, value in (
        ("Target", data.get("target", "")),
        ("Date", report_date),
        ("Assessor", data.get("assessor", "security-scanner agent")),
        ("Overall risk", data.get("overall_risk", "Not rated")),
        ("Classification", "Confidential: internal use only"),
    ):
        row = meta.add_row().cells
        cell_text(row[0], label, bold=True)
        cell_text(row[1], value)
    overall = norm_sev(data.get("overall_risk"))
    if str(data.get("overall_risk", "")).strip():
        shade(meta.rows[3].cells[1], SEV_COLOR.get(overall, "5D6D7E"))
        cell_text(meta.rows[3].cells[1], data.get("overall_risk"), bold=True, white=True)

    # Executive summary
    doc.add_heading("1. Executive summary", level=1)
    doc.add_paragraph(data.get("executive_summary", ""))

    counts = {s: 0 for s in SEVERITIES}
    for f in findings:
        counts[norm_sev(f.get("severity"))] += 1
    t = doc.add_table(rows=2, cols=len(SEVERITIES))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, sev in enumerate(SEVERITIES):
        cell_text(t.rows[0].cells[i], sev, bold=True, white=True)
        shade(t.rows[0].cells[i], SEV_COLOR[sev])
        cell_text(t.rows[1].cells[i], counts[sev], bold=True)
        for r in (0, 1):
            t.rows[r].cells[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

    # Scope and method
    doc.add_heading("2. Scope and methodology", level=1)
    doc.add_paragraph(data.get("scope", ""))
    bullets(doc, data.get("methodology"))

    # Findings overview
    doc.add_heading("3. Findings overview", level=1)
    if findings:
        ov = doc.add_table(rows=1, cols=5)
        ov.style = "Table Grid"
        for i, h in enumerate(("ID", "Title", "Severity", "Location", "Status")):
            cell_text(ov.rows[0].cells[i], h, bold=True, white=True)
            shade(ov.rows[0].cells[i], "1E2A4A")
        for f in findings:
            sev = norm_sev(f.get("severity"))
            row = ov.add_row().cells
            cell_text(row[0], f.get("id", ""))
            cell_text(row[1], f.get("title", ""))
            cell_text(row[2], sev, bold=True, white=True)
            shade(row[2], SEV_COLOR[sev])
            cell_text(row[3], f.get("location", ""))
            cell_text(row[4], f.get("status", "Open"))
    else:
        doc.add_paragraph("No findings were recorded.")

    # Detailed findings
    doc.add_heading("4. Detailed findings", level=1)
    for f in findings:
        sev = norm_sev(f.get("severity"))
        doc.add_heading(f"{f.get('id', '')}  {f.get('title', '')}".strip(), level=2)
        d = doc.add_table(rows=0, cols=2)
        d.style = "Table Grid"
        for label, key in (
            ("Severity", None),
            ("CVSS 3.1", "cvss"),
            ("STRIDE", "stride"),
            ("CIA impact", "cia"),
            ("Location", "location"),
            ("Status", "status"),
        ):
            value = sev if key is None else f.get(key)
            if not value:
                continue
            row = d.add_row().cells
            cell_text(row[0], label, bold=True)
            if key is None:
                cell_text(row[1], value, bold=True, white=True)
                shade(row[1], SEV_COLOR[sev])
            else:
                cell_text(row[1], value)
        for label, key in (
            ("Description", "description"),
            ("Evidence", "evidence"),
            ("Impact", "impact"),
            ("Recommendation", "recommendation"),
        ):
            if f.get(key):
                p = doc.add_paragraph()
                p.add_run(label + ": ").bold = True
                run = p.add_run(str(f[key]))
                if key == "evidence":
                    run.font.name = "Consolas"
                    run.font.size = Pt(9.5)

    # Strengths, actions, limits
    doc.add_heading("5. Security strengths", level=1)
    bullets(doc, data.get("strengths") or ["None recorded."])
    doc.add_heading("6. Prioritised recommendations", level=1)
    for item in data.get("recommendations") or ["None recorded."]:
        doc.add_paragraph(str(item), style="List Number")
    doc.add_heading("7. Limitations", level=1)
    bullets(doc, data.get("limitations") or ["None recorded."])

    footer = doc.sections[0].footer.paragraphs[0]
    footer.text = f"{data.get('target', '')} security assessment, {report_date}. Confidential."
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER

    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"security-assessment-{report_date}.docx"
    n = 2
    while path.exists():
        path = out_dir / f"security-assessment-{report_date}-{n}.docx"
        n += 1
    doc.save(path)
    return path


def main():
    if len(sys.argv) != 3:
        sys.exit("Usage: build_security_report.py <findings.json> <output_dir>")
    try:
        data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        sys.exit(f"Could not read findings JSON: {exc}")
    print(build(data, Path(sys.argv[2])))


if __name__ == "__main__":
    main()
