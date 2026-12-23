"""PDF version of a finalized report (reportlab, no external services)."""
from __future__ import annotations

import io
from datetime import datetime
from xml.sax.saxutils import escape

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (BaseDocTemplate, Frame, Image as RLImage, KeepTogether, PageTemplate, Paragraph, Spacer,
                                Table, TableStyle)

INK = colors.HexColor("#14222e")
MUTED = colors.HexColor("#5b6b78")
LINE = colors.HexColor("#d5dde3")
TEAL = colors.HexColor("#0f766e")
TEAL_BG = colors.HexColor("#e6f3f1")
SOFT = colors.HexColor("#f4f7f9")
AMBER = colors.HexColor("#b45309")

S = {
    "body": ParagraphStyle("body", fontName="Helvetica", fontSize=9.2, leading=13, textColor=INK, alignment=TA_LEFT),
    "small": ParagraphStyle("small", fontName="Helvetica", fontSize=8, leading=11, textColor=MUTED),
    "h": ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=11.5, leading=15, textColor=TEAL, spaceBefore=12, spaceAfter=5),
    "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=8.6, leading=11.2, textColor=INK),
    "cellb": ParagraphStyle("cellb", fontName="Helvetica-Bold", fontSize=8.6, leading=11.2, textColor=INK),
    "head": ParagraphStyle("head", fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=colors.white),
    "ref": ParagraphStyle("ref", fontName="Helvetica", fontSize=8.4, leading=11.4, textColor=INK, leftIndent=14, firstLineIndent=-14,
                          spaceAfter=4),
}


def P(text, style="body"):
    return Paragraph(escape(str(text)).replace("\n", "<br/>"), S[style])


def _pct(v):
    return "not assessed" if v is None else f"{round(v * 100)}%"


def _annotated(path, findings, size=620):
    """The X-ray with a lettered box for each approved finding that has a location."""
    im = Image.open(path).convert("RGB")
    im.thumbnail((size, size))
    d = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 22)
    except OSError:
        font = ImageFont.load_default()
    w, h = im.size
    for f in findings:
        b = f.get("bbox")
        if not b or not sum(b):
            continue
        x0, y0, x1, y1 = b[0] * w, b[1] * h, b[2] * w, b[3] * h
        d.rectangle([x0, y0, x1, y1], outline=(250, 204, 21), width=3)
        d.rectangle([x0, max(0, y0 - 26), x0 + 26, max(26, y0)], fill=(250, 204, 21))
        d.text((x0 + 6, max(0, y0 - 26)), f["letter"], fill=(20, 34, 46), font=font)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    buf.seek(0)
    return buf, w, h


def _table(data, widths, head=True, zebra=True, extra=()):
    t = Table(data, colWidths=widths, repeatRows=1 if head else 0)
    st = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
          ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
          ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE)]
    if head:
        st += [("BACKGROUND", (0, 0), (-1, 0), TEAL)]
    if zebra:
        st += [("ROWBACKGROUNDS", (0, 1 if head else 0), (-1, -1), [colors.white, SOFT])]
    t.setStyle(TableStyle(st + list(extra)))
    return t


def _bar(score, width=36 * mm, h=4.2 * mm):
    from reportlab.graphics.shapes import Drawing, Rect
    d = Drawing(width, h)
    d.add(Rect(0, h * 0.28, width, h * 0.44, fillColor=colors.HexColor("#e3e9ee"), strokeColor=None))
    if score:
        d.add(Rect(0, h * 0.28, width * max(0.02, min(1, score)), h * 0.44, fillColor=TEAL if score >= 0.6 else (AMBER if score >= 0.35 else MUTED),
                   strokeColor=None))
    return d


def render(report: dict, image_path=None) -> bytes:
    buf = io.BytesIO()
    pt, st, doc_ = report["patient"], report["study"], report.get("doctor")
    W, H = A4
    M = 16 * mm

    def chrome(c, d):
        c.saveState()
        c.setFillColor(TEAL)
        c.rect(0, H - 14 * mm, W, 14 * mm, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 13)
        c.drawString(M, H - 9.2 * mm, "MediSynapse")
        c.setFont("Helvetica", 9)
        c.drawRightString(W - M, H - 9.2 * mm, "Chest X-ray report")
        c.setFillColor(MUTED)
        c.setFont("Helvetica", 7.5)
        c.drawString(M, 9 * mm, f"{pt['name']}  |  MRN {pt['mrn']}  |  Study {report['study_id']}")
        c.drawRightString(W - M, 9 * mm, f"Page {d.page}")
        c.restoreState()

    doc = BaseDocTemplate(buf, pagesize=A4, leftMargin=M, rightMargin=M, topMargin=22 * mm, bottomMargin=16 * mm,
                          title=f"Chest X-ray report - {pt['name']}", author="MediSynapse")
    doc.addPageTemplates([PageTemplate(id="p", frames=[Frame(M, 16 * mm, W - 2 * M, H - 38 * mm, id="f", leftPadding=0,
                                                              rightPadding=0, topPadding=0, bottomPadding=0)], onPage=chrome)])
    avail = W - 2 * M
    story = []

    def fmt_dt(s):
        try:
            return datetime.fromisoformat(s).strftime("%d %b %Y, %H:%M UTC")
        except (TypeError, ValueError):
            return s or ""

    # patient
    story.append(P("Patient", "h"))
    age = f"{pt['age']} years" if pt.get("age") else ""
    sex = {"M": "Male", "F": "Female", "O": "Other"}.get(pt.get("sex") or "", "")
    rows = [
        [P("Name", "small"), P(pt["name"], "cellb"), P("MRN", "small"), P(pt["mrn"], "cell")],
        [P("Age / sex", "small"), P(", ".join(x for x in (age, sex) if x) or "Not recorded", "cell"), P("Date of birth", "small"), P(pt.get("dob") or "Not recorded", "cell")],
        [P("Blood group", "small"), P(pt.get("blood_group") or "Not recorded", "cell"), P("Smoking", "small"), P(pt.get("smoking") or "Not recorded", "cell")],
        [P("Allergies", "small"), P(pt.get("allergies") or "None recorded", "cell"), P("Conditions", "small"), P(pt.get("conditions") or "None recorded", "cell")],
        [P("Medications", "small"), P(pt.get("medications") or "None recorded", "cell"), P("Study", "small"), P(f"{st['title']}\n{fmt_dt(st['created'])}", "cell")],
    ]
    story.append(_table(rows, [24 * mm, avail / 2 - 24 * mm, 24 * mm, avail / 2 - 24 * mm], head=False, zebra=False))

    # history
    h = report["history"]
    story.append(P("Clinical history", "h"))
    if h["text"]:
        story.append(P(h["text"]))
        story.append(Spacer(1, 3))
    pres = ", ".join(f"{p['label']}" + (f" ({p['duration']})" if p.get("duration") else "") for p in h["present"]) or "none recorded"
    absn = ", ".join(h["absent"]) or "none recorded"
    story.append(P(f"Symptoms present: {pres}", "body"))
    story.append(P(f"Symptoms the patient does not have: {absn}", "body"))

    # image + findings
    story.append(P("X-ray findings (approved by the doctor)", "h"))
    fs = report["findings"]
    img_flow = None
    if image_path:
        try:
            ib, w, hh = _annotated(image_path, fs)
            iw = 58 * mm
            img_flow = RLImage(ib, width=iw, height=iw * hh / w)
        except Exception:  # an unreadable stored image must not stop the report
            img_flow = None
    if fs:
        rows = [[Paragraph(x, S["head"]) for x in ("", "Finding", "Location", "Severity", "Confidence", "Doctor")]]
        for f in fs:
            rows.append([P(f["letter"], "cellb"), P(f["label"], "cellb"), P(f["location"], "cell"), P(f["severity"].capitalize(), "cell"),
                         P("Added by doctor" if f["ai_score"] is None else (_pct(f["ai_score"]) + (f" as {f['ai_label']}" if f["source"] == "edited" else "")), "cell"), P(f["doctor_status"], "cell")])
        cols = [6 * mm, 25 * mm, 23 * mm, 17 * mm, 21 * mm, 0]
        cols[-1] = (avail - (64 * mm if img_flow else 0)) - sum(cols[:-1])
        ft = _table(rows, cols)
        if img_flow:
            lay = Table([[img_flow, ft]], colWidths=[64 * mm, avail - 64 * mm])
            lay.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                     ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
            story.append(lay)
        else:
            story.append(ft)
        notes = [f for f in fs if f.get("note") or f.get("pattern_estimate") or f.get("ctr")]
        for f in notes:
            bits = []
            if f.get("pattern_estimate"):
                pe = f["pattern_estimate"]
                bits.append(f"Pattern: {pe['label']} about {round(pe['share'] * 100)}% of the airspace pattern ({pe['source']}).")
            if f.get("ctr"):
                bits.append(f"Cardiothoracic ratio {f['ctr']}.")
            if f.get("note"):
                bits.append(f"Doctor's note: {f['note']}")
            story.append(Spacer(1, 2))
            story.append(P(f"{f['letter']}. " + " ".join(bits), "small"))
    else:
        row = [[P("The doctor did not confirm any abnormal finding on this X-ray.", "body")]]
        t = Table(row, colWidths=[avail])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), TEAL_BG), ("TOPPADDING", (0, 0), (-1, -1), 8),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 8), ("LEFTPADDING", (0, 0), (-1, -1), 10)]))
        story.append(t)
        if img_flow:
            story.append(Spacer(1, 6))
            story.append(img_flow)

    # all classes
    story.append(P("AI confidence for every condition", "h"))
    story.append(P("Scores are the model's estimate for each condition on this image, combined with the symptom history where relevant. "
                   "They are not diagnoses. Conditions this engine cannot assess are marked as such.", "small"))
    story.append(Spacer(1, 4))
    ct = report["class_table"]
    assessed = sorted([r for r in ct if r["score"] is not None], key=lambda r: -r["score"])
    skipped = [r["label"] for r in ct if r["score"] is None]
    rows = [[Paragraph(x, S["head"]) for x in ("Condition", "Group", "AI confidence", "", "Doctor's decision")]]
    for r in assessed:
        rows.append([P(r["label"], "cellb" if r["decision"] else "cell"), P(r.get("group") or "", "cell"), P(_pct(r["score"]), "cell"), _bar(r["score"]),
                     P(r["decision"] or "", "cell")])
    bw = [52 * mm, 30 * mm, 24 * mm, 40 * mm, 0]
    bw[-1] = avail - sum(bw[:-1])
    tbl = _table(rows, bw)
    story.append(tbl)
    if skipped:
        story.append(Spacer(1, 4))
        story.append(P("Not assessed by this engine: " + ", ".join(skipped) + ".", "small"))

    # references
    story.append(P("Medical references", "h"))
    if report["references"]:
        story.append(P("Sources supporting the approved findings. Each link opens the article or guideline.", "small"))
        story.append(Spacer(1, 3))
        for i, c in enumerate(report["references"], start=1):
            url = c.get("url") or ""
            link = f' <link href="{escape(url)}" color="#0f766e">{escape(url)}</link>' if url else ""
            story.append(Paragraph(f"<b>{i}.</b> {escape(c['title'])}. <i>{escape(c.get('source') or '')}</i>{link}", S["ref"]))
    else:
        story.append(P("No references: no abnormal finding was confirmed.", "small"))

    # impression
    sig = []
    sig.append(P("Doctor's final impression", "h"))
    imp = Table([[P(report["impression"] or "Not provided", "body")]], colWidths=[avail])
    imp.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), TEAL_BG), ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                             ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                             ("LINEBEFORE", (0, 0), (0, -1), 3, TEAL)]))
    sig.append(imp)
    if report.get("plan"):
        sig += [Spacer(1, 6), P("Recommended plan", "cellb"), Spacer(1, 2), P(report["plan"])]
    if doc_:
        sig.append(Spacer(1, 10))
        det = " | ".join(x for x in (doc_.get("specialty"), doc_.get("hospital"), f"Reg. no. {doc_['license_no']}" if doc_.get("license_no") else None) if x)
        sig.append(P(f"Signed by {doc_['name']}", "cellb"))
        sig.append(P(det, "small"))
        sig.append(P(f"Finalized {fmt_dt(report.get('finalized_at'))}", "small"))
    story.append(KeepTogether(sig))
    story.append(Spacer(1, 12))
    story.append(P(report["disclaimer"], "small"))

    doc.build(story)
    return buf.getvalue()
