---
name: offer-engine
description: Run a daily job-application sprint. Scout roles from company job boards, tailor a resume and cover letter to each posting, fill the applications in Chrome, find a hiring contact and draft a note, get one approval from the user, then submit and log every role to a tracker.
---

# Offer Engine — daily job applications

Goal: a set number of quality applications a day (default 5) toward real interviews. Do everything except the decisions only the user can make. Every fact on a resume, cover letter or form must already be in `resume_master.json` or come from the user in chat. Never invent numbers, employers, tools or dates.

## First run: set up

1. Copy `engine/resume/resume_master.example.json` to `engine/resume/resume_master.json` and fill it with the user's real history. Ask the user for anything missing. Define up to three "lanes" (role families the user is going after), each with its own headline, summary and skills.
2. Edit `engine/job_scout.py`: the `LANES` patterns (job titles to keep), `LOC_OK` / `LOC_BAD` (locations to keep or drop) and the tier lists (companies to prioritise).
3. Edit `engine/boards.json`: company slug → board type (`gh` Greenhouse, `ashby`, `lever`). Add the companies the user wants.
4. Pick a tracker: a spreadsheet, a Notion database or a markdown table. One row per role.
5. Ask the user for their standard answers (below) and save them in `resume_master.json` under `portal` and `confirmed_answers`.

Needs Python 3 with `reportlab` (`pip install reportlab`) and a browser the agent can drive (Claude in Chrome or similar).

## Where everything lives

- `engine/job_scout.py` + `boards.json`. Run: `python3 job_scout.py --days 7`. Output: `scout_latest.json` (key "jobs") and `scout_latest.md`.
- `engine/resume/resume_master.json`: single source of truth (contact, lanes, current-role bullets, metrics, experience, credentials, education). The current role's bullets live under `eln_bullets` and its header under `eln_role`.
- `engine/resume/make_resume.py`: `python3 make_resume.py --tailor tailor/KEY.json --out out` (PDF + .txt + Report.md with parse checks and keyword coverage).
- `engine/resume/make_cover.py`: `python3 make_cover.py covers/KEY.json --out out`
- `engine/resume/tailor/example.json` and `covers/example.json`: copy as the template for each role.

## Daily run

1. Read the tracker first. Skip any company + title already applied, passed or ready.
2. Run the scout. Pick roles that fit a lane and the user's location rules. Avoid more than 2 roles at one company per day, and respect each company's application limits.
3. Pull each job description from the public API and re-check it is open and where it is located:
   - Greenhouse: `https://boards-api.greenhouse.io/v1/boards/SLUG/jobs/ID?questions=true` (also lists the form questions)
   - Ashby: `https://api.ashbyhq.com/posting-api/job-board/SLUG?includeCompensation=true`
   - Lever: `https://api.lever.co/v0/postings/SLUG?mode=json`
   Send a User-Agent header or Ashby fails.
4. For each role write `tailor/KEY.json` (lane, company, role, headline, summary, skills [[label, text] x3], eln [bullet ids], eln_title, jd_keywords using the posting's exact words, jd_gaps_ok, file_label) and `covers/KEY.json` (company, role, greeting, 4–5 paragraphs, file_label, tailor). The job title must appear in the cover's first paragraph.
5. Build both PDFs. Open the Report.md: keyword coverage should be 88% or higher, with only the company name allowed to be missing. Add a missing keyword to a skills line only when it is true for the user.
6. Fill each application in the browser. Upload the tailored resume; attach the cover letter wherever there is a field for one.
7. Stop and send the user ONE message: the list of roles (company, title, location, pay, one-line fit), every question you could not answer from known facts, and the outreach drafts. Wait for their go.
8. After approval, submit each one, screenshot the confirmation, and write the role to the tracker: status "applied", applied date, follow-up due 7 days out, location, pay, url, why, next action.

## Contacts and outreach (every application)

- Find one person on LinkedIn: the likely hiring manager, the recruiter for that team, or a 2nd-degree connection at the company. Read-only search.
- Draft one connection note under 300 characters, built only from master facts: role name, 1 or 2 real numbers, a one-line ask.
- Save it on the role in the tracker (contact name, title, why, note, status "drafted").
- Never send a connection request or message without the user's OK for each one.
- Search LinkedIn in a new tab. Never navigate a tab that holds a filled application.

## Standard answers (collect once, then reuse)

Legal and preferred name, email, phone, location and relocation stance, LinkedIn and website, work authorization and sponsorship, in-office stance, current employer, salary approach (default: the posted range), veteran status, demographics (default: decline), how did you hear (default: company website), start date.

## Always ask the user, never guess

- Non-compete, non-solicit or NDA questions.
- "Have you worked or interviewed here before" when it is not already known.
- Any arbitration agreement, AI-policy confirmation, certification, signature or initials box. Name it in the approval message; enter it only after the user says go.
- Essay questions a company says must be the applicant's own words: ask questions and shape the user's words; never write it from scratch.
- Any fact not in `resume_master.json`.

## Form tactics

- Getting files into the browser: write PDFs to the `out/` folder, then hand them to the browser's upload tool.
- Greenhouse: plain text fields can be set with the native value setter plus input/change/blur events. Dropdowns are react-select: click the field, type a filter word, screenshot, then click the option. Never press Enter on a Greenhouse form; it can submit early. Some fields that look like text boxes are dropdowns.
- Ashby: real clicks and typing only. Don't run a script right before a click-and-type, or the typing gets lost. Upload to the Resume field, not "Autofill from resume". After any tab switch, retype name, email and LinkedIn before submitting.
- Before submitting, read the field values back and check every required answer is set.
- Keep each filled tab open until it is submitted.

## Writing rules

- Present the user as qualified, using their closest real experience. Never invent facts, and answer screening questions truthfully.
- Plain, direct sentences. No double dashes.
- Exact numbers only for headline metrics the user confirmed. Round granular campaign numbers ("hundreds", "a handful").
- Show every short answer you wrote to the user in the approval message.

## Done means

Every confirmation screenshotted, every tracker row set to applied, and a short report: what went in, what is waiting on the user, and the next follow-up date.
