# Grading rules — C / B / F / U

The centre of the check is **whether the cited work actually exists**. A 100 % bibliographic match is
not required; a merely similar work is not a match.

## Grades

| Grade | Meaning | Conditions |
|---|---|---|
| **C** | exists; no or minor error | A same work with a legitimate source was found and the differences are nil or explained by typos, notation, romanisation, Hanja/Hangul, missing subtitle, abbreviated journal name, or edition |
| **B** | exists; one significant bibliographic error | A matching work is confirmed and **exactly one** of the six areas has a significant error |
| **F** | not confirmable / conflict | ① `not_found`: not found after a proper search and candidate comparison (full-title *and* author+keyword searches in ≥ 2 systems) ② `direct_conflict`: the DOI, URL, or stated publication location points to a **different work** ③ `two_area_errors`: compared with a specific matching work, significant errors in **two or more independent areas** ④ `identity_change`: even one area is replaced or altered enough to change the work's identity (e.g. all authors replaced; both the subject and the core topic of the title replaced) |
| **U** | judgment withheld | ① `exhausted`: all 15 searches used and access limits or thin records still prevent a decision ② `no_candidate`: no candidate could be found so a proper comparison could not be completed ③ `non_scholarly`: not a scholarly work (presentation slides, internal document, periodical, web page) that cannot be traced by web search ④ `access_limited`: the record exists only behind a login/CAPTCHA/403 and nothing indexed confirms it |

Same-work criterion: when a work presumed to be the same is found but the main areas show **partial
errors in two or more areas, a complete change in one area, or a mix of these**, grade F. A single
significant error → B. Only minor differences → C.

## The six areas (`--areas` values)

1. **제목** title — the research subject, variables, or relationship differ (word order, a missing subtitle, or translation alone is not significant)
2. **저자** authors — the first/main author is someone else, or significant authors are added or removed (one co-author missing from a long list is minor)
3. **자료유형** material type — thesis, journal article, conference paper, report, book, chapter cited as a different type
4. **출처** source — a different journal, publisher, institution, or university
5. **연도** year — clearly different year (online-first vs print, or translation vs original, is explainable → C)
6. **권호쪽수** volume/issue/pages — volume, issue, pages, article number or report number clearly differ

A typo is not a significant error. **Never fold two areas into one**: a wrong journal *and* that
journal's volume/pages are two areas (출처 + 권호쪽수) → F. An author replacement is judged on its
own: replacing all authors is `identity_change` even when the DOI resolves to the cited title; replacing
one co-author of several is B (저자).

## Link status (`--link`)

| Value | Meaning | Handling |
|---|---|---|
| `none` | no DOI/URL in the citation | — |
| `ok` | resolves to the cited work | — |
| `broken` | 404 / does not resolve / typo-level break | supplementary check required; a work confirmed by another route is graded on its other fields, not F for the broken link alone |
| `wrong_work` | resolves to a **different** work or page | **F** (`direct_conflict`), even if the cited work exists elsewhere |

Before `wrong_work`: re-read the verbatim citation to rule out a line-break or extraction split in the
DOI, then confirm the resolved record really is another work (not a 404, not the same work under a
different title form).

## Search cap: 15 per reference

Every logged search counts: the script's DOI / Crossref / OpenAlex calls, the CNKI attempt and its
fallback, each WebSearch, each WebFetch of a search page. Follow the order in `search-playbook.md`
and stop as soon as existence is confirmed. When the cap is reached the item is `U exhausted` unless the
evidence already supports C, B, or F. Never exceed the cap.

## Explainable differences (still C)

- an almost identical title from another edition or printing at the same publisher
- Hanja vs Hangul, simplified vs traditional Chinese, romanisation, translated title, spacing, punctuation
- a legitimate reprint, translation, or another edition, once confirmed to be the same work
- online-first year vs print year; a conference paper later published as the same-titled article when the citation's type/source match either version

## Not a confirmation of existence

- a similar but different work (same topic by another author, similar title from another year)
- the outlet's or institution's homepage loading, or other pages of the same site existing
- a same-title item whose author, year, or source cannot be compared
- only indirect mentions (lists, guides, citing papers) with neither the record nor its exact index entry confirmed; for institutional manuals and other non-scholarly material grade U `non_scholarly`
- an automatic `candidate` you have not compared yourself

## Minimum for confirming existence (C or B)

Compare the title plus **at least one** of author, year, or source against an actual record (a Crossref,
OpenAlex, RISS, KCI, CNKI, or Google Scholar result line counts as a record). If the page itself returns
403 or needs a login but a search engine shows **that exact document** indexed (title + URL on the
original domain), that counts.

## Before an F

- re-read the citation as extracted: rule out merged/split entries and line-break errors
- consider typos, other editions, other addresses, Hanja/Hangul and romanised forms
- a 404 or one zero-result search needs a follow-up; neither alone justifies F
- `not_found` requires full-title and author+keyword searches in at least two different systems (the script enforces ≥ 2 recorded searches)
- distinguish a real block (login wall, 403, CAPTCHA) from a scripting block (`robots`, dynamic page); a page that opens in a normal browser is not "unavailable"

## Paper-level verdict (computed by report.py)

- F ≥ 1 or B ≥ 3 → **의심 검토 대상** (suspect; needs review)
- otherwise U ≥ 1 or any item ungraded → **판단 보류** (judgment withheld)
- otherwise → **의심 기준 미해당** (does not meet the suspicion criteria); 1–2 B with no U also lands here

## Wording

F is a statement about *verifiability within this procedure*, not about the author's intent. Reports
and summaries say "not confirmable", "identifier points to another work", "two areas differ" — never
"fabricated by the author", "fraud", or similar.
