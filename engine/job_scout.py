#!/usr/bin/env python3
"""
Job Scout — Offer Engine scout.

Pulls live postings from ~100 company job boards (Greenhouse / Ashby / Lever APIs)
plus Google Careers, keeps roles that match your lanes and locations (edit LANES and LOC_OK below),
pre-scores them, and writes:
  - scout_latest.json   (all matches, for the agent to score + tailor)
  - scout_latest.md     (readable table, newest/highest first)

Usage:  python3 job_scout.py [--days 30] [--out DIR]
No API keys needed. Standard library only.
"""
import json, re, sys, html, argparse, urllib.request, urllib.parse
import concurrent.futures as cf
from datetime import datetime, timezone, timedelta
from pathlib import Path

HERE = Path(__file__).parent
UA = {"User-Agent": "Mozilla/5.0 (job-scout; personal use)"}

# ---------------------------------------------------------------- lanes
LANES = {
    "A · AI Solutions": [
        r"solutions? (engineer|architect|consultant)", r"forward[- ]deployed", r"customer engineer",
        r"deployment (strategist|engineer|lead)", r"implementation", r"sales engineer",
        r"technical account", r"ai (engineer|strategist|specialist|consultant)", r"applied ai",
        r"agent (engineer|strategist|builder)", r"automation", r"onboarding (engineer|specialist)",
        r"technical success", r"customer success", r"solutions lead", r"ai outcome",
    ],
    "B · DevRel & Education": [
        r"developer (relations|advocate|educator|experience)", r"devrel", r"\bcommunity\b",
        r"enablement", r"\beducat", r"trainer", r"training", r"curriculum", r"professional learning",
        r"instructional", r"academy", r"learning (specialist|designer|experience|partner)",
        r"technical writer", r"content (engineer|developer)", r"solutions? educator",
    ],
    "C · AI Marketing & Creator": [
        r"product marketing", r"creator", r"partnership", r"partner (manager|lead|development)",
        r"content (marketing|strategist|lead|creator|producer)", r"brand (marketing|strategist|manager)",
        r"growth marketing", r"\bartist", r"\bmusic", r"creative (strategist|director|lead|producer)",
        r"social media", r"video (producer|editor|lead)", r"marketing manager", r"evangelist",
        r"field marketing", r"lifecycle", r"go[- ]to[- ]market", r"\bgtm\b", r"storytell",
    ],
}
EXCLUDE = re.compile(
    r"\b(intern|internship|phd|research (scientist|engineer)|staff software|principal|vice president|"
    r"\bvp\b|chief|counsel|legal|accountant|payroll|recruit|people partner|security engineer|"
    r"data center|land development|hardware|mandarin|japanese|korean|german|french|spanish|"
    r"software engineer|engineering manager|data scientist|full[- ]stack|post-?training|machine learning|"
    r"manager,? (of )?applied ai|applied ai engineering|\bml\b|infrastructure|site reliability|"
    r"singapore|london|tokyo|sydney|dublin|paris|bangalore|india|emea|apac|latam)\b", re.I)
SENIOR = re.compile(r"\b(director|head of|senior manager|staff|lead,)\b", re.I)

LOC_OK = re.compile(
    r"(new york|nyc|brooklyn|manhattan|new jersey|\bnj\b|jersey city|hoboken|newark|remote|"
    r"united states|\busa?\b|anywhere|north america|east coast|us-remote)", re.I)
LOC_BAD = re.compile(r"(canada only|uk only|remote.{0,8}(uk|europe|emea|india|canada|brazil|mexico)|"
                     r"^(london|toronto|berlin|paris|dublin|singapore|sydney)|,\s*(uk|germany|france|india))", re.I)

FOREIGN = re.compile(r"(abu dhabi|uae|tokyo|japan|s[aã]o paulo|brazil|madrid|spain|korea|seoul|ottawa|canada|toronto|"
                     r"vancouver|montreal|mexico|germany|berlin|munich|amsterdam|stockholm|zurich|tel aviv|"
                     r"london|dublin|paris|singapore|sydney|india|bangalore|warsaw|lisbon)", re.I)

# Tier tags drive priority. Edit these lists for the companies you care about most.
TIER = {
    "google": "T1 North Star",
    # AI-native + creator / media / music AI — fastest loops, value builder-operators
    **{c: "T2 Fast Lane" for c in """elevenlabs suno descript heygen synthesia runway pika opusclip captions
        restream gamma lovable replit n8n zapier clay claylabs relevanceai lindy dust granola notion
        sierra decagon harvey writer cohere perplexity anthropic openai langchain llamaindex baseten
        modal typeface later sproutsocial hootsuite vaynermedia patreon substack spotify splice
        distrokid kickstarter squarespace webflow""".split()},
    # AI education — Google cert + teaching record is a direct match
    **{c: "T2 Edu Lane" for c in """magicschool khanacademy coursera duolingo codepath pursuit
        generalassembly multiverse guild outschool springboard udemy 2u masterclass thinkific""".split()},
}

# ---------------------------------------------------------------- fetchers
def get_json(url):
    req = urllib.request.Request(url, headers=UA)
    return json.load(urllib.request.urlopen(req, timeout=25))

def get_text(url):
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")

def strip(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()

def fetch_greenhouse(slug):
    d = get_json(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs")
    for j in d.get("jobs", []):
        yield dict(company=slug, title=j.get("title", ""), location=(j.get("location") or {}).get("name", ""),
                   url=j.get("absolute_url", ""), posted=j.get("updated_at") or j.get("first_published"),
                   source="greenhouse", id=f"gh-{slug}-{j.get('id')}")

def fetch_ashby(slug):
    d = get_json(f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true")
    for j in d.get("jobs", []):
        if j.get("isListed") is False:
            continue
        locs = [j.get("location") or ""] + [x.get("location", "") for x in j.get("secondaryLocations") or []]
        loc = "; ".join(l for l in locs if l)
        if j.get("isRemote") or (j.get("workplaceType") or "").lower() == "remote":
            loc += " (Remote)"
        comp = (j.get("compensation") or {}).get("compensationTierSummary") or ""
        yield dict(company=slug, title=j.get("title", ""), location=loc, url=j.get("jobUrl", ""),
                   posted=j.get("publishedAt"), source="ashby", id=f"ab-{slug}-{j.get('id')}", comp=comp)

def fetch_lever(slug):
    d = get_json(f"https://api.lever.co/v0/postings/{slug}?mode=json")
    for j in d:
        cat = j.get("categories") or {}
        ts = j.get("createdAt")
        posted = datetime.fromtimestamp(ts / 1000, timezone.utc).isoformat() if ts else None
        yield dict(company=slug, title=j.get("text", ""), location=cat.get("location", "") + (
                   " (Remote)" if (j.get("workplaceType") or "") == "remote" else ""),
                   url=j.get("hostedUrl", ""), posted=posted, source="lever", id=f"lv-{slug}-{j.get('id')}")

GOOGLE_QUERIES = [
    "Developer Relations", "Developer Advocate", "Customer Engineer AI", "Workspace Customer Engineer",
    "Product Marketing AI", "Product Marketing Manager GenMedia", "Google for Education", "Education",
    "Brand Marketing Manager", "Solutions Consultant", "Product Deployment Engineer", "Partner Manager AI",
    "YouTube Music", "Creator Partnerships", "Program Manager AI", "Technical Solutions", "Gemini",
    "Enablement", "Training", "Community",
]

def fetch_google():
    seen = {}
    for q in GOOGLE_QUERIES:
        for loc in ["New York, NY, USA", "United States"]:
            params = urllib.parse.urlencode([("q", q), ("location", loc)])
            try:
                h = get_text(f"https://www.google.com/about/careers/applications/jobs/results/?{params}")
            except Exception:
                continue
            for card in h.split('<li class="lLd3Je"')[1:]:
                m = re.search(r'jobs/results/(\d{10,})-([a-z0-9-]+)', card)
                t = re.search(r'<h3 class="QJPWVe">(.*?)</h3>', card)
                if not m:
                    continue
                jid = m.group(1)
                if jid in seen:
                    continue
                text = strip(card)
                title = strip(t.group(1)) if t else m.group(2).replace("-", " ").title()
                locm = re.search(r"place\s+(.*?)\s+(Minimum qualifications|bar_chart|$)", text)
                loc = locm.group(1) if locm else ""
                if not loc:
                    lm = re.findall(r"([A-Z][a-zA-Z .]+, [A-Z]{2}, USA|Remote[^|;]*)", text)
                    loc = "; ".join(dict.fromkeys(lm))
                lvl = re.search(r"\b(Early|Mid|Advanced|Director\+?)\b", text)
                mq = re.search(r"Minimum qualifications\s+(.*?)\s+Learn more", text)
                seen[jid] = dict(company="google", title=title, location=loc,
                                 url=f"https://www.google.com/about/careers/applications/jobs/results/{jid}-{m.group(2)}",
                                 posted=None, source="google", id=f"g-{jid}",
                                 level=lvl.group(1) if lvl else "", min_quals=(mq.group(1) if mq else "")[:600])
    return list(seen.values())

# ---------------------------------------------------------------- scoring
def lane_of(title):
    hits = []
    for lane, pats in LANES.items():
        if any(re.search(p, title, re.I) for p in pats):
            hits.append(lane)
    return hits

def prescore(job):
    """Heuristic 0-100 before the LLM agent does the real fit scoring against the Proof Bank."""
    s = 50
    lanes = job["lanes"]
    s += 10 * min(len(lanes), 2)
    t = job["title"].lower()
    loc = job["location"].lower()
    if job["tier"].startswith("T1"):
        s += 10
    elif job["tier"].startswith("T2"):
        s += 8
    if re.search(r"new york|nyc|brooklyn|new jersey|jersey city|hoboken", loc):
        s += 8
    elif "remote" in loc:
        s += 6
    if re.search(r"\b(ai|genai|generative|agent|gemini|llm|creator|music|education|educator|workspace|genmedia)\b", t):
        s += 10
    if SENIOR.search(t):
        s -= 8
    if re.search(r"\b(ii|iii|associate|specialist|manager)\b", t) and not SENIOR.search(t):
        s += 3
    mq = job.get("min_quals", "")
    yrs = [int(x) for x in re.findall(r"(\d+) years", mq)]
    if yrs and max(yrs) >= 8:
        s -= 15
    elif yrs and max(yrs) >= 6:
        s -= 5
    if re.search(r"(new|recent|posted today|days ago)", job.get("posted_label", "")):
        s += 2
    return max(0, min(100, s))

# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=30, help="ignore board postings older than N days")
    ap.add_argument("--out", default=str(HERE))
    ap.add_argument("--boards", default=str(HERE / "boards.json"))
    a = ap.parse_args()

    boards = json.load(open(a.boards))
    jobs, errors = [], []

    def run(item):
        slug, kind = item
        fn = {"gh": fetch_greenhouse, "ashby": fetch_ashby, "lever": fetch_lever}[kind]
        try:
            return list(fn(slug))
        except Exception as e:
            errors.append(f"{slug}/{kind}: {e}")
            return []

    with cf.ThreadPoolExecutor(10) as ex:
        for res in ex.map(run, [(s, k) for s, k in boards.items()]):
            jobs.extend(res)
    try:
        jobs.extend(fetch_google())
    except Exception as e:
        errors.append(f"google: {e}")

    cutoff = datetime.now(timezone.utc) - timedelta(days=a.days)
    out = []
    for j in jobs:
        title, loc = j["title"], j.get("location", "")
        if EXCLUDE.search(title) or EXCLUDE.search(loc if j["source"] == "google" else ""):
            continue
        lanes = lane_of(title)
        if not lanes:
            continue
        if loc and (not LOC_OK.search(loc) or LOC_BAD.search(loc)):
            continue
        if re.search(FOREIGN, loc) and not re.search(r"new york|nyc|new jersey|united states|\bus\b|usa|u\.s\.", loc, re.I):
            continue
        if j["source"] == "google" and not re.search(r"new york|new jersey", loc, re.I):
            continue
        if j.get("posted"):
            try:
                p = datetime.fromisoformat(j["posted"].replace("Z", "+00:00"))
                if p < cutoff:
                    continue
                j["posted"] = p.date().isoformat()
            except Exception:
                pass
        j["lanes"] = lanes
        j["tier"] = TIER.get(j["company"], "T3 Wide Net")
        j["prescore"] = prescore(j)
        out.append(j)

    out.sort(key=lambda x: (-x["prescore"], x.get("posted") or "0000"), reverse=False)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    Path(a.out).mkdir(parents=True, exist_ok=True)
    json.dump({"generated": stamp, "count": len(out), "errors": errors, "jobs": out},
              open(Path(a.out) / "scout_latest.json", "w"), indent=1)

    lines = [f"# Job Scout — {stamp}", "",
             f"{len(out)} matching roles across {len(boards)} boards + Google Careers. "
             f"Pre-score is a keyword heuristic; the agent re-scores the top ones against the Proof Bank.", "",
             "| Pre | Tier | Company | Role | Lane | Location | Posted | Link |",
             "|---|---|---|---|---|---|---|---|"]
    for j in out[:150]:
        lane = ", ".join(l.split(" · ")[0] for l in j["lanes"])
        lines.append(f"| {j['prescore']} | {j['tier']} | {j['company']} | {j['title'].replace('|','/')} | {lane} | "
                     f"{(j.get('location') or '')[:40].replace('|','/')} | {j.get('posted') or j.get('level','')} | [open]({j['url']}) |")
    if errors:
        lines += ["", "**Fetch errors:** " + "; ".join(errors[:10])]
    (Path(a.out) / "scout_latest.md").write_text("\n".join(lines))
    print(f"{len(out)} matches, {len(errors)} errors -> {a.out}")

if __name__ == "__main__":
    main()
