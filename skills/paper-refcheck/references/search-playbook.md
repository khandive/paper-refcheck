# Search playbook — up to 15 searches per reference

Principle: search **author + key terms** rather than the full title; spacing, Hanja, and punctuation
cause misses. Record every search you actually run with `grade.py <work> search N ...` (a URL you only
constructed does not count; a WebSearch or WebFetch you ran does). Stop as soon as the work is confirmed.

## Order

1. **Identifier** — DOI / PMID / URL in the citation (the script already resolved the DOI).
   - resolves to a different work → re-check the verbatim citation → still different → `--link wrong_work` → **F** `direct_conflict`
   - does not resolve / 404 → `--link broken` → continue; confirm by other routes
2. **Scholarly databases** (choose by language and type; each is one search)
   - Google Scholar: WebSearch `"<author>" <key terms>` or WebFetch `https://scholar.google.com/scholar?q=<author+key terms>` (Scholar may block fetches; a blocked fetch is `blocked`, not `no_hit`)
   - Crossref / OpenAlex (already run by the script; re-query with a different phrasing only if the citation text was noisy): WebFetch `https://api.crossref.org/works?rows=3&query.bibliographic=<author title words>` or `https://api.openalex.org/works?search=<title words>`
   - **Korean**: WebSearch `<저자> <핵심어> site:kci.go.kr` ; `site:riss.kr` ; `site:dl.nanet.go.kr` (국회도서관) ; `site:nl.go.kr` (국립중앙도서관) ; `site:dbpia.co.kr` ; `site:kiss.kstudy.com` ; `site:scienceon.kisti.re.kr`. RISS record pages can be opened with WebFetch to compare fields.
   - **Chinese-script** (`lang: zh`, simplified or traditional): the **CNKI routine first** — `cnki_search.py "<题名>" --work <work> --item N` (one attempt; a CAPTCHA/TLS block is recorded as `blocked`), then **one** WebSearch `"<题名>" site:cnki.net`. Both are system `cnki`. If an indexed abstract page (`kns.cnki.net/kcms2/article/abstract?...`) appears, open it with WebFetch and compare 题名·作者·刊名·年·卷(期)·页. Afterwards: Google Scholar, `site:wanfangdata.com.cn`, `site:cqvip.com`, `site:airitilibrary.com` (Taiwan), `site:ncl.edu.tw`, each through WebSearch only. Never solve the 安全验证 puzzle.
   - **Japanese**: WebSearch `site:cir.nii.ac.jp` (CiNii), `site:jstage.jst.go.jp`, `site:ndlsearch.ndl.go.jp`
   - **Medicine / nursing**: WebFetch `https://pubmed.ncbi.nlm.nih.gov/?term=<author+title words>` or `https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term=<...>`
   - **Books**: WebSearch `"<title>" <author> <publisher>`; `site:worldcat.org`; Google Books; the publisher's catalogue; 국립중앙도서관 / 국회도서관 for Korean books; NDL for Japanese; CNKI/国家图书馆 (`site:nlc.cn`) for Chinese
   - **Theses / dissertations**: RISS (`site:riss.kr <저자> <핵심어> 학위논문`), ProQuest (`site:proquest.com`), the university repository (`site:<univ domain> <title words>`), CNKI for Chinese theses (same routine), NDL for Japanese
3. **Publisher, journal, repository, issuer** — find the site via WebSearch, open the record with WebFetch, compare the fields. For reports and government documents: the issuing body's site (`site:<ministry domain> "<report title>"`), report number if given. Absence from the issuer's site alone is not F; many ministry reports are not online.
4. **News and web pages** — WebSearch `"<핵심 제목>" site:<outlet domain>`; add date, reporter, or alternative title words. The outlet's front page loading proves nothing; find the article page or its exact index entry.
5. **General web search** (last) — WebSearch with the full title in quotes, then author + key terms without quotes.

## By type

| Type | Main systems | Watch for |
|---|---|---|
| Korean journal article | KCI `site:`, RISS, DBpia, Scholar | Hanja titles, spacing, journal renamed; a one-digit volume or society-name-as-journal is an error of 권호쪽수 / 출처 |
| Korean thesis | RISS thesis, university repository | degree level, university, year |
| Korean book / report | 국립중앙도서관, 국회도서관, issuer site | editions, report numbers |
| English journal article | DOI, Crossref, OpenAlex, Scholar, PubMed | volume/issue/pages, online-first years |
| English book / chapter | Crossref, OpenAlex, WorldCat, publisher | edition differences; a chapter cited as a book (자료유형 + 출처 may both differ) |
| Chinese article / thesis | **CNKI routine**, Scholar, 万方, 维普 | simplified vs traditional is not an error; journal 刊名 vs 学报 confusion is |
| Japanese article | CiNii, J-STAGE, NDL | kanji variants |
| Conference paper | Scholar, proceedings site, IEEE/ACM DL, KCI/RISS | same title later as a journal article (type/source) |
| Report / grey literature | issuer site, 국회도서관, Scholar | if the source is unclear and nothing is indexed → U `non_scholarly` |
| Statute / standard | government law portals, standards body | — |
| Web page / dataset | `site:` search of the owning domain, Wayback Machine (`web.archive.org/web/*/<url>`) | a dead URL whose archived copy matches is C with `--link broken` |

## Recording

- `--system`: doi, crossref, openalex, scholar, kci, riss, nanet, nl, pubmed, cnki, publisher, journal_site, repository, websearch, site_search, news_site, fetch, other
- `--result`: `hit` (a candidate record found), `no_hit` (search ran, nothing relevant), `blocked` (CAPTCHA, 403, login wall, TLS error, dynamic page), `mismatch` (a record found that is clearly a different work)
- WebSearch budget: at most **2 WebSearch calls per item**; the rest of the 15 should be API/WebFetch lookups of specific record pages. When WebSearch is exhausted for the session, leave the item ungraded (report lists it) rather than forcing a verdict.
