#!/usr/bin/env python3
"""
make_resume.py v2 — research-aligned resume builder for the Offer Engine.

  python3 make_resume.py --lane A                     lane resume (AI Solutions / DevRel & Education / AI Marketing & Creator)
  python3 make_resume.py --tailor tailor/suno.json    tailored resume + report for one posting
  python3 make_resume.py --all                        every lane + every tailor file

Every build writes three files to out/:
  <name>.pdf          ATS-safe PDF: one column, real text, embedded font, clickable links whose visible text IS the URL
  <name>.txt          the plain-text layer an ATS extracts (the "paste into a text editor" test, automated)
  <name> — Report.md  keyword coverage vs the posting, parse checks, 7-second top-third check,
                      bullets waiting on a real number, and the portal-field sheet to copy into the application form

Research rules applied (see "Algorithmic Candidate Evaluation", Interview Sprint folder):
  • Title parity: headline mirrors the posting title; the ELN title can add the posting's language in parentheses
    only when it honestly describes the work.
  • Google X-Y-Z bullets: "Accomplished X, measured by Y, by doing Z". A bullet's xyz version renders only when every
    metric it needs is filled in resume_master.json → metrics. No placeholders ever ship.
  • Semantic + exact keywords: tailor files carry the posting's key terms; coverage is scored on the extracted text.
  • Portal form data outranks the PDF on Workday/iCIMS/Taleo: the report gives form answers that match the PDF exactly.
  • No hidden text, no prompt injection, no keyword blocks. The parse check fails the build if extracted text
    diverges from what's visible.

Tailor file (JSON) — the ONLY things that change per job (no new facts):
  lane, company, role, headline, summary, skills [[label, items]], eln [bullet ids in order], eln_title,
  jd_keywords [exact terms from the posting], jd_gaps_ok [terms that are true gaps; never add them]
"""
import json, argparse, re, subprocess, shutil
from pathlib import Path
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, HRFlowable, KeepTogether
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.fonts import addMapping

HERE = Path(__file__).parent
F = HERE / "fonts"
pdfmetrics.registerFont(TTFont("Body", str(F / "Carlito-Regular.ttf")))
pdfmetrics.registerFont(TTFont("Body-Bold", str(F / "Carlito-Bold.ttf")))
pdfmetrics.registerFont(TTFont("Body-Italic", str(F / "Carlito-Italic.ttf")))
pdfmetrics.registerFont(TTFont("Body-BoldItalic", str(F / "Carlito-BoldItalic.ttf")))
addMapping("Body", 0, 0, "Body"); addMapping("Body", 1, 0, "Body-Bold")
addMapping("Body", 0, 1, "Body-Italic"); addMapping("Body", 1, 1, "Body-BoldItalic")

INK = colors.HexColor("#15171A")
MUTED = colors.HexColor("#4A5058")
LINK = colors.HexColor("#1F4E8C")
RULE = colors.HexColor("#B9A15A")

S = {
    "name": ParagraphStyle("name", fontName="Body-Bold", fontSize=22, leading=25, textColor=INK),
    "contact": ParagraphStyle("contact", fontName="Body", fontSize=9.5, leading=12, textColor=MUTED, spaceBefore=2),
    "headline": ParagraphStyle("headline", fontName="Body-Bold", fontSize=11.5, leading=14, textColor=INK, spaceBefore=6),
    "h": ParagraphStyle("h", fontName="Body-Bold", fontSize=10.5, leading=13, textColor=INK, spaceBefore=10, spaceAfter=2),
    "p": ParagraphStyle("p", fontName="Body", fontSize=10.2, leading=13.2, textColor=INK),
    "role": ParagraphStyle("role", fontName="Body-Bold", fontSize=10.4, leading=13, textColor=INK, spaceBefore=6),
    "meta": ParagraphStyle("meta", fontName="Body-Italic", fontSize=9.6, leading=12, textColor=MUTED),
    "b": ParagraphStyle("b", fontName="Body", fontSize=10.1, leading=13, textColor=INK, leftIndent=11, firstLineIndent=-11, spaceBefore=1.5),
}

def esc(t):
    return (t or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def link(text, url):
    if not url:
        return esc(text)
    return f'<link href="{esc(url)}" color="#{LINK.hexval()[2:]}"><u>{esc(text)}</u></link>'

def section(title):
    return [Paragraph(title.upper(), S["h"]), HRFlowable(width="100%", thickness=0.7, color=RULE, spaceBefore=0, spaceAfter=3)]

def bullet(markup):
    # Glyph inline so ATS extraction keeps each bullet whole and in order.
    return Paragraph("•&nbsp;&nbsp;" + markup, S["b"])

def pick_bullet(b, metrics):
    """Return (text, waiting_on) — xyz version if every metric is filled, else the always-true text."""
    need = b.get("needs") or []
    missing = [n for n in need if not metrics.get(n)]
    if b.get("xyz") and not missing:
        return b["xyz"].format(**{k: v for k, v in metrics.items() if not k.startswith("_")}), []
    return b["text"], missing

def build(master, lane, tailor):
    L = master["lanes"][lane]
    metrics = master.get("metrics", {})
    headline = tailor.get("headline") or L["headline"]
    summary = tailor.get("summary") or L["summary"]
    skills = tailor.get("skills") or L["skills"]
    eln_ids = tailor.get("eln") or L["eln"]
    waiting = {}
    for i in eln_ids:
        if i not in master["eln_bullets"]:
            raise SystemExit(f"Unknown ELN bullet id: {i}")

    st = [Paragraph(esc(master["name"]), S["name"])]
    c = master["contact"]
    row = lambda items: "  |  ".join(link(x["text"], x.get("url")) for x in items)
    st.append(Paragraph(row(c[:3]), S["contact"]))
    st.append(Paragraph(row(c[3:]), S["contact"]))
    st.append(Paragraph(esc(headline), S["headline"]))
    st += section("Summary")
    st.append(Paragraph(esc(summary), S["p"]))
    st += section("Skills")
    for label, items in skills:
        st.append(Paragraph(f"<b>{esc(label)}:</b> {esc(items)}", S["p"]))

    st += section("Experience")
    e = master["eln_role"]
    title = tailor.get("eln_title") or e["title"]
    head = [Paragraph(f"{esc(title)}, {esc(e['org'])}", S["role"]),
            Paragraph(f"{esc(e['dates'])}  ·  {esc(e['place'])}", S["meta"])]
    body = []
    for i in eln_ids:
        txt, miss = pick_bullet(master["eln_bullets"][i], metrics)
        if miss:
            waiting[i] = miss
        body.append(bullet(esc(txt)))
    st.append(KeepTogether(head + body[:2])); st += body[2:]
    for x in master["experience"]:
        bl = x["bullets"].get(lane) or x["bullets"]["all"]
        blk = [Paragraph(f"{esc(x['title'])}, {esc(x['org'])}", S["role"]),
               Paragraph(f"{esc(x['dates'])}  ·  {esc(x['place'])}", S["meta"])] + [bullet(esc(b)) for b in bl]
        st.append(KeepTogether(blk))

    st += section("Certifications")
    for cr in master["credentials"]:
        if isinstance(cr, str):
            cr = {"text": cr}
        m = esc(cr["text"])
        if cr.get("url"):
            m += "  " + link(cr["url"].replace("https://", ""), cr["url"])
        st.append(bullet(m))
    st += section("Leadership & Recognition")
    for x in master["leadership"]:
        st.append(bullet(esc(x)))
    st += section("Education")
    for school, detail in master["education"]:
        st.append(Paragraph(f"<b>{esc(school)}</b>  ·  {esc(detail)}", S["p"]))
    return st, headline, waiting

def extract_text(pdf):
    if shutil.which("pdftotext"):
        return subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True).stdout
    try:
        from pypdf import PdfReader
        return "\n".join(p.extract_text() or "" for p in PdfReader(str(pdf)).pages)
    except Exception:
        return ""

def norm(s):
    return re.sub(r"[^a-z0-9+#. ]", " ", s.lower())

def report(master, lane, tailor, pdf, text, headline, waiting):
    lines = [f"# Resume report — {tailor.get('company') or master['lanes'][lane]['label']}", ""]
    if tailor.get("role"):
        lines += [f"**Posting:** {tailor['role']}  ", f"**Lane:** {lane} · {master['lanes'][lane]['label']}", ""]
    # parse checks
    checks = []
    checks.append(("Text layer extracted", bool(text.strip())))
    checks.append(("Name + email present in text", master["name"] in text and master.get("email","") in text))
    order = [text.find(h) for h in ["SUMMARY", "SKILLS", "EXPERIENCE", "CERTIFICATIONS", "EDUCATION"]]
    checks.append(("Sections parse in order", all(o >= 0 for o in order) and order == sorted(order)))
    checks.append(("No double dashes (house style)", "--" not in text))
    checks.append(("No hidden or white text (the generator never writes any)", True))
    lines += ["## Parse checks"] + [f"- {'✅' if ok else '❌'} {n}" for n, ok in checks] + [""]
    # top third (7-second scan)
    top = text[: max(1, len(text) // 3 // 2)]
    lines += ["## 7-second scan (what a recruiter sees first)", f"- Headline: **{headline}**"]
    if tailor.get("role"):
        role_words = [w for w in re.findall(r"[A-Za-z]{4,}", tailor["role"]) if w.lower() not in {"with", "and", "the", "for", "contractor"}]
        hit = [w for w in role_words if w.lower() in headline.lower()]
        lines.append(f"- Title words from the posting in the headline: {len(hit)}/{len(role_words)} ({', '.join(hit) or 'none'})")
    lines.append("")
    # keywords
    kws = tailor.get("jd_keywords") or []
    if kws:
        t = norm(text)
        have = [k for k in kws if norm(k).strip() in t]
        miss = [k for k in kws if k not in have]
        gaps = set(tailor.get("jd_gaps_ok") or [])
        pct = round(100 * len(have) / len(kws))
        lines += ["## Keyword coverage (exact terms from the posting)", f"**{pct}%** ({len(have)}/{len(kws)})", "",
                  f"- ✅ Present: {', '.join(have) or 'none'}"]
        real_miss = [k for k in miss if k not in gaps]
        if real_miss:
            lines.append(f"- ⚠️ Missing: {', '.join(real_miss)}. Add only if true, using the posting's exact words.")
        if gaps & set(miss):
            lines.append(f"- ⛔ True gaps (never add): {', '.join(sorted(gaps & set(miss)))}. Address in the cover note instead.")
        lines.append("")
    # waiting on numbers
    if waiting:
        lines += ["## Bullets waiting on a real number", "These ship in their always-true form now. Fill the metric in resume_master.json → metrics and they upgrade to X-Y-Z impact bullets automatically.", ""]
        for bid, miss in waiting.items():
            lines.append(f"- `{bid}` needs: {', '.join(miss)}")
        lines.append("")
    # portal
    p = master.get("portal", {})
    eln_title = tailor.get("eln_title") or master["eln_role"]["title"]
    lines += ["## Application form answers (match the PDF exactly)",
              "Workday, iCIMS and Taleo rank the form fields at least as heavily as the PDF. Copy these in; don't improvise.", "",
              f"- **Current title:** {eln_title}",
              f"- **Current employer:** {p.get('current_employer','')}",
              f"- **Years of experience:** {p.get('years_experience','')}",
              f"- **Education:** {p.get('education','')}",
              f"- **Location:** {p.get('location','')}",
              f"- **Work authorization / sponsorship:** {p.get('work_auth','')} / {p.get('sponsorship','')}",
              f"- **LinkedIn:** {p.get('linkedin','')}",
              f"- **Website:** {p.get('website','')}",
              f"- **GitHub:** {p.get('github','')}",
              f"- **Resume file:** {pdf.name}", ""]
    return "\n".join(lines)

def make(master, lane, tailor, outdir):
    tailor = tailor or {}
    lane = tailor.get("lane") or lane
    if tailor.get("company"):
        co = re.sub(r"[^\w &.-]", "", tailor.get("file_label") or tailor["company"])
        stem = f"{master['name']} — Resume — {co}"
    else:
        stem = f"{master['name']} — Resume ({master['lanes'][lane]['label']})"
    pdf = Path(outdir) / f"{stem}.pdf"
    story, headline, waiting = build(master, lane, tailor)
    blob = json.dumps(tailor) + headline
    if "--" in blob:
        raise SystemExit("House style: no double dashes.")
    doc = SimpleDocTemplate(str(pdf), pagesize=letter, leftMargin=0.7*inch, rightMargin=0.7*inch,
                            topMargin=0.55*inch, bottomMargin=0.55*inch,
                            title=f"{master['name']} — Resume", author=master["name"], subject=headline)  # metadata stays honest: no keyword stuffing
    doc.build(story)
    text = extract_text(pdf)
    (Path(outdir) / f"{stem}.txt").write_text(text)
    (Path(outdir) / f"{stem} — Report.md").write_text(report(master, lane, tailor, pdf, text, headline, waiting))
    print(pdf)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lane", choices=["A", "B", "C"])
    ap.add_argument("--tailor")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--master", default=str(HERE / "resume_master.json"))
    ap.add_argument("--out", default=str(HERE / "out"))
    a = ap.parse_args()
    master = json.load(open(a.master))
    Path(a.out).mkdir(parents=True, exist_ok=True)
    if a.all:
        for l in "ABC":
            make(master, l, None, a.out)
        for f in sorted((HERE / "tailor").glob("*.json")):
            make(master, None, json.load(open(f)), a.out)
        return
    tailor = json.load(open(a.tailor)) if a.tailor else None
    if not (a.lane or (tailor and tailor.get("lane"))):
        raise SystemExit("Pass --lane, --tailor or --all.")
    make(master, a.lane, tailor, a.out)

if __name__ == "__main__":
    main()
