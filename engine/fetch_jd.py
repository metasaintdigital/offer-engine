#!/usr/bin/env python3
"""Fetch a job posting (description, location, pay, form questions) from a public job-board API.

Usage:
  python3 fetch_jd.py URL [URL ...]          # Greenhouse, Ashby or Lever job URLs
  python3 fetch_jd.py --out jd/today.json URL ...
Writes JSON: {key: {company, title, location, workplace, pay, questions, url, text}}.
"""
import json, re, sys, html, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (job-sprint)"}

def get(u):
    return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30))

def strip(h):
    t = re.sub(r"<[^>]+>", "\n", html.unescape(html.unescape(h or "")))
    return re.sub(r"\n\s*\n+", "\n", t).strip()

def pay_from(text):
    m = re.findall(r"\$[\d,.]+K?\s*(?:-|–|—|to)\s*\$[\d,.]+K?", text)
    return m[0] if m else None

def fetch(url):
    m = re.search(r"greenhouse\.io/(?:embed/job_app\?for=)?([\w-]+)(?:/jobs/|&token=)(\d+)", url) or re.search(r"[?&]gh_jid=(\d+)", url)
    if m and len(m.groups()) == 2:
        slug, jid = m.groups()
        j = get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs/{jid}?questions=true")
        text = strip(j.get("content"))
        return f"{slug}-{jid}", {"company": slug, "title": j["title"], "location": j["location"]["name"], "workplace": None,
            "pay": pay_from(text), "questions": [q["label"] + (" *" if q.get("required") else "") for q in j.get("questions", [])],
            "url": f"https://job-boards.greenhouse.io/{slug}/jobs/{jid}", "text": text}
    m = re.search(r"jobs\.ashbyhq\.com/([\w.-]+)/([0-9a-f-]{36})", url)
    if m:
        slug, jid = m.groups()
        for x in get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true")["jobs"]:
            if x["id"] == jid:
                return f"{slug}-{jid[:8]}", {"company": slug, "title": x["title"], "location": x.get("location"), "workplace": x.get("workplaceType"),
                    "pay": (x.get("compensation") or {}).get("compensationTierSummary"), "questions": None,
                    "url": f"https://jobs.ashbyhq.com/{slug}/{jid}", "text": x.get("descriptionPlain", "")}
        raise SystemExit(f"CLOSED or not found: {url}")
    m = re.search(r"jobs\.lever\.co/([\w.-]+)/([0-9a-f-]{36})", url)
    if m:
        slug, jid = m.groups()
        x = get(f"https://api.lever.co/v0/postings/{slug}/{jid}?mode=json")
        text = x.get("descriptionPlain", "") + "\n" + "\n".join(l.get("text", "") + "\n" + strip(l.get("content")) for l in x.get("lists", []))
        return f"{slug}-{jid[:8]}", {"company": slug, "title": x["text"], "location": (x.get("categories") or {}).get("location"), "workplace": x.get("workplaceType"),
            "pay": pay_from(text), "questions": None, "url": x.get("hostedUrl", url), "text": text}
    raise SystemExit(f"Unsupported URL: {url}")

if __name__ == "__main__":
    args = sys.argv[1:]; out = None
    if args[:1] == ["--out"]: out, args = args[1], args[2:]
    res = {}
    for u in args:
        try: k, v = fetch(u); res[k] = v; print(f"OK  {k} | {v['title']} | {v['location']} | {v['pay']}")
        except SystemExit as e: print(f"ERR {e}")
        except Exception as e: print(f"ERR {u}: {e}")
    if out: json.dump(res, open(out, "w"), indent=1); print("->", out)
    else: print(json.dumps({k: {**v, "text": v["text"][:1500]} for k, v in res.items()}, indent=1))
