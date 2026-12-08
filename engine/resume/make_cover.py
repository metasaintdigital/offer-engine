#!/usr/bin/env python3
"""
make_cover.py — cover letter PDFs for the Offer Engine, matched to the tailored resume.

  python3 make_cover.py covers/suno.json         -> out/Your Name — Cover Letter — Company.pdf (+ .txt + coverage line)
  python3 make_cover.py --all

Cover file (JSON): company, role, greeting, paragraphs[], optional signoff.
Rules (same research as the resume): the role title appears verbatim in the first sentence (title parity),
claims come only from resume_master.json / the Proof Bank, keywords are checked against the matching
tailor/<company>.json jd_keywords, one page, real text, no hidden content, no double dashes.
"""
import json, argparse, re, subprocess, shutil
from pathlib import Path
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from make_resume import S, esc, link, HERE, extract_text, norm

def build(c, master, outdir):
    co = re.sub(r"[^\w &.-]", "", c.get("file_label") or c["company"])
    stem = f"{master['name']} — Cover Letter — {co}"
    pdf = Path(outdir) / f"{stem}.pdf"
    body = json.dumps(c)
    if "--" in body:
        raise SystemExit("House style: no double dashes.")
    if c["role"].split(" (")[0].lower() not in " ".join(c["paragraphs"][:1]).lower():
        print(f"  ! {co}: role title isn't verbatim in the first paragraph (title parity)")
    st = [Paragraph(esc(master["name"]), S["name"])]
    ct = master["contact"]
    row = lambda items: "  |  ".join(link(x["text"], x.get("url")) for x in items)
    st += [Paragraph(row(ct[:3]), S["contact"]), Paragraph(row(ct[3:]), S["contact"]), Spacer(1, 16)]
    st.append(Paragraph(f"<b>Re: {esc(c['role'])}, {esc(c['company'])}</b>", S["p"]))
    st.append(Spacer(1, 10))
    st.append(Paragraph(esc(c["greeting"]), S["p"]))
    st.append(Spacer(1, 8))
    for p in c["paragraphs"]:
        st.append(Paragraph(esc(p), S["p"])); st.append(Spacer(1, 8))
    st.append(Paragraph(esc(c.get("signoff", "Thank you for your time,")), S["p"]))
    st.append(Spacer(1, 14))
    st.append(Paragraph(f"<b>{esc(master['name'])}</b>", S["p"]))
    doc = SimpleDocTemplate(str(pdf), pagesize=letter, leftMargin=0.9*inch, rightMargin=0.9*inch,
                            topMargin=0.7*inch, bottomMargin=0.7*inch,
                            title=f"{master['name']} — Cover Letter — {c['company']}", author=master["name"])
    doc.build(st)
    text = extract_text(pdf)
    (Path(outdir) / f"{stem}.txt").write_text(text)
    tf = HERE / "tailor" / f"{c.get('tailor') or co.lower()}.json"
    cov = ""
    if tf.exists():
        kws = json.load(open(tf)).get("jd_keywords", [])
        gaps = set(json.load(open(tf)).get("jd_gaps_ok", []))
        t = norm(text)
        have = [k for k in kws if norm(k).strip() in t]
        miss = [k for k in kws if k not in have and k not in gaps]
        if kws:
            cov = f"{round(100*len(have)/len(kws))}% keyword coverage" + (f"; missing: {', '.join(miss)}" if miss else "")
    pages = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True).stdout if shutil.which("pdfinfo") else ""
    if "Pages:           1" not in pages and pages:
        print(f"  ! {co}: cover letter runs past one page")
    print(pdf, "|", cov)
    return pdf, cov

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cover", nargs="?")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--out", default=str(HERE / "out"))
    a = ap.parse_args()
    master = json.load(open(HERE / "resume_master.json"))
    Path(a.out).mkdir(parents=True, exist_ok=True)
    files = sorted((HERE / "covers").glob("*.json")) if a.all else [Path(a.cover)]
    for f in files:
        build(json.load(open(f)), master, a.out)

if __name__ == "__main__":
    main()
