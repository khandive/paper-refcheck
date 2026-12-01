---
name: paper-refcheck
description: Reference hallucination check for a whole paper. Extracts EVERY reference from a paper (URL/HTML, PDF, DOI, or pasted reference list), confirms each cited work exists via DOI → Crossref/OpenAlex → KCI·RISS·국회도서관·국립중앙도서관·PubMed·CNKI → publisher/repository → web search (≤15 searches per reference), grades each C/B/F/U, and gives a paper-level verdict with a Markdown report. Use whenever someone asks to verify, fact-check, or hallucination-check a paper's references / bibliography / 참고문헌 검증 / 인용 실재 확인 / 参考文献核查. Not for in-text citation checks, plagiarism, or body-text review.
license: MIT
---

# paper-refcheck — does every cited work actually exist?

The question is **existence**, not perfect bibliography. For each reference you decide whether the
cited work can be confirmed in a legitimate record, grade it **C / B / F / U**, and the script derives
the paper verdict. Record only the verdict and its basis: no recommendations, no commentary on the
authors, no "limitations" section.

Read `${CLAUDE_SKILL_DIR}/references/grading-rules.md` and `${CLAUDE_SKILL_DIR}/references/search-playbook.md`
before grading anything. They are the standard; this file is the procedure.

Scripts (stdlib only; PDF input additionally needs the `pypdf` package). Always call them as **one literal command**,
with `-I`, from outside the download folder, every option value double-quoted:

```
python -X utf8 -I ${CLAUDE_SKILL_DIR}/scripts/extract_refs.py  <input> --out <work>/refs.json [--source-label "..."] [--pages a-b]
python -X utf8 -I ${CLAUDE_SKILL_DIR}/scripts/resolve_refs.py  <work>/refs.json --out <work>/work.json
python -X utf8 -I ${CLAUDE_SKILL_DIR}/scripts/grade.py         <work>/work.json status | show | search | set | accept-auto | unset
python -X utf8 -I ${CLAUDE_SKILL_DIR}/scripts/cnki_search.py   "<题名>" --work <work>/work.json --item N
python -X utf8 -I ${CLAUDE_SKILL_DIR}/scripts/report.py        <work>/work.json --out <work>/report.md --json <work>/summary.json [--lang ko|en]
```
(On macOS/Linux use `python3` if `python` is missing.) Run `--help` on any script for details.
Claude Code will ask permission for each script run and web lookup unless the user allows them; a user who wants
fewer prompts can add rules such as `Bash(python -X utf8 -I *paper-refcheck/scripts/*)`, `WebSearch`, `WebFetch`
to their own settings. The plugin does not pre-approve any tool.

## 0. Set up

0. **Preflight — Python is required and is not part of Claude Code.** Run `python --version` (on macOS/Linux also try
   `python3 --version`). You need **3.11 or newer**. If the command is missing or older, stop and tell the user
   that Python 3.11 or newer must be installed first, following the official installation instructions for their
   operating system (python.org downloads page; on Windows choose the option that adds Python to PATH). For PDF input also
   check that the `pypdf` package imports; if not, ask the user to install it with their package manager (pip) following the
   pypdf project's instructions. Do **not** fall back to grading by hand without the scripts: the 15-search cap, the
   search log, the B/F rule checks and the report all depend on them.
1. Create a working folder in the current project, e.g. `refcheck-<short-slug>/`, with an empty `input/` inside it.
   The downloaded page or PDF goes in `input/` and nothing else; never run an interpreter *from* that folder.
2. Get the paper:
   - URL → fetch the page with WebFetch and save the reference section to `input/refs.txt` (one entry per line), or ask the user to save the article page from their browser as `input/page.html`. Do not run shell download commands.
   - PDF → copy it to `input/`.
   - DOI only → resolve it (`https://doi.org/<doi>`) to find the full text, then as above.
   - Pasted reference list → save as `input/refs.txt`, one entry per line or numbered.
3. Say what you are about to do in one line, including how many references you expect if known.

## 1. Extract every reference

`extract_refs.py` writes `refs.json` with all items (`no`, verbatim `text`, `doi`, `url`, `pmid`, `lang`).
**Read the printed list and fix it before going on**: merged entries, split entries, running heads or
page numbers glued into an item, footnotes mistaken for references. Edit `refs.json` directly (keep `no`
unique). A scanned PDF yields nothing: ask the user for the reference text (or the page images) instead.
Never drop a reference to save time and never sample: the whole list is the scope.

## 2. Automatic first pass

`resolve_refs.py` resolves each DOI, runs one Crossref and one OpenAlex query per item, compares the best
record with the citation (title / authors / year / volume-pages / container) and sets
`auto.status`: `strong_match`, `candidate`, `no_hit`, `doi_conflict`, `doi_unresolved`. It suggests `C`
only for `strong_match`; it never suggests B/F/U. Every API call is logged in `searches` and counts
toward the 15 per item. Re-running continues from items still `pending` (resume is free).

## 3. Grade

Check `grade.py <work> status`, then work through the items:

**a. strong_match** — `grade.py <work> show --status strong_match`. Read each `best` record against the
citation. If title, authors, year and location agree (minor typos allowed) run
`grade.py <work> accept-auto` (or `--items 1,4-9` for a subset). Anything that does not agree is graded
by hand like the others. Do not accept a match you have not looked at.

**b. everything else** — one item at a time, following the search order in `search-playbook.md`:
   1. DOI/URL first. A DOI that resolves to a *different* work is `wrong_work` → F (`direct_conflict`).
      A DOI that does not resolve is `broken`: confirm the work by other routes; broken alone is not F.
   2. Scholarly databases: Google Scholar / KCI / RISS / 국회도서관 / 국립중앙도서관 / PubMed via WebSearch
      `site:` queries (and WebFetch of the record page when needed). Search **author + key terms**, not
      the whole title, because spacing and Hanja cause misses.
   3. **Chinese-script items (`lang: zh`)**: before anything else run the single CNKI routine —
      `cnki_search.py "<题名>" --work <work> --item N`. It prints the CNKI URLs, makes one attempt, and
      records the result. CNKI almost always answers scripts with a CAPTCHA (安全验证): **never solve or
      bypass it**. On `blocked`, do ONE WebSearch `"<题名>" site:cnki.net` and record it as system `cnki`.
      If an abstract page is indexed, open it with WebFetch and compare the fields. Then continue with
      Google Scholar / 万方 / 维普 only via WebSearch results (those sites also use bot checks).
   4. Publisher, journal, university repository, report issuer; news articles via `"기사 제목" site:<outlet>`.
   5. General web search last.
   Record **every** search you actually run: `grade.py <work> search N --system <sys> --query "<q>" --result hit|no_hit|blocked|mismatch`.
   The script refuses the 16th search: then the item is `U --u-basis exhausted` unless the evidence
   already collected supports C/B/F. Keep WebSearch to **at most 2 per item** (it has a session budget);
   prefer WebFetch of a specific record page and the scripted APIs.
   6. Grade: `grade.py <work> set N --grade X --areas ... --f-basis/--u-basis ... --link ... --matched "<record found>" --reason "<what was compared, what differs>"`.
      The reason must name the record you compared and the differing areas. The script enforces:
      B = exactly one area; F `two_area_errors` ≥ 2 areas; F needs a basis; `wrong_work` is always F.

**c. Many items** — if more than ~15 items need manual work, you may dispatch batches of item numbers
to the `ref-verifier` agent (same work.json, disjoint item sets, each agent runs the same `grade.py`
calls). You still review every F/B it returns against the rules before reporting.

## 4. Report and resume

`report.py` writes `report.md` (table: grade, areas, link status, searches, citation, basis; then F/B
details; then the rules) and `summary.json`. The paper verdict is computed, never typed:
F ≥ 1 or B ≥ 3 → **의심 검토 대상**; else U ≥ 1 → **판단 보류**; else **의심 기준 미해당**.
Ungraded items make the verdict 판단 보류 and are listed, so a long paper can be finished in a later
session by re-running from step 3 on the same `work.json`.

Tell the user: the counts, the verdict, the path to `report.md`, and the F/B items in one line each
(citation → what the record shows). Use the report's wording: F means *not confirmable / identifier
points elsewhere*, not an accusation. If WebSearch ran out, say which items are still ungraded.

## Hard rules (from grading-rules.md; do not soften)

- Two significant areas wrong → F. Never fold "wrong journal + its volume/pages" into one area.
- All authors replaced, or the title's subject and topic both replaced → F even if a work with that identifier exists.
- A mismatched DOI/URL attached to the citation → F, even if the cited work exists elsewhere.
- A similar but different work, a loading homepage, an indirect mention, or a same-title item whose author/year cannot be compared is **not** confirmation.
- Before any F: re-read the verbatim citation for extraction errors; consider typos, other editions, Hanja/Hangul and romanisation; run full-title *and* author+keyword searches in at least two systems.
- Minimum for C/B: title plus at least one of author / year / source compared against an actual record (a RISS/Scholar result line counts).
- Never solve CAPTCHAs, never log in, never scrape around a block; a blocked site is `blocked` and the item moves on or becomes U (`access_limited`).
- Do not re-grade items already graded in `work.json` unless the user asks; do not change `text`.
