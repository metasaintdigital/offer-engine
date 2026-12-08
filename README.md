# Offer Engine

A free agent skill that runs your job search every day: it scouts company job boards, rewrites your resume and cover letter for each posting, fills the applications, finds a hiring manager and drafts a note to them, then waits for your one "go" before it submits and logs everything.

Built by Malik Saint · maliksaint.com

## Install

1. Copy this folder into your skills folder (for Claude Code: `~/.claude/skills/offer-engine/`), or upload it as a skill in your Claude app.
2. `pip install reportlab`
3. Say: "Set up the Offer Engine." It walks you through filling `engine/resume/resume_master.json` and your job lanes.
4. Every day after that: "Run my Offer Engine."

## What's inside

- `SKILL.md` — the instructions the agent follows
- `engine/job_scout.py` + `boards.json` — pulls live postings from Greenhouse, Ashby and Lever boards (no API keys)
- `engine/resume/make_resume.py`, `make_cover.py` — tailored, ATS-checked PDFs with a keyword coverage report
- `engine/resume/*example.json` — templates for your profile, a tailored resume and a cover letter

It never submits, sends a message or signs anything without your OK.

MIT License.
