"""Automatic first pass: resolve DOIs and query Crossref / OpenAlex for every reference.

Usage:
  python -X utf8 -I resolve_refs.py <workdir>/refs.json --out <workdir>/work.json [--items 3,7-9]
         [--sleep 1.0] [--no-openalex] [--mailto <contact e-mail, optional>]

Reads refs.json (from extract_refs.py), writes work.json (the working file every later
step edits). For each item it
  1. resolves the DOI (Crossref, then doi.org content negotiation) when one is cited,
  2. runs one Crossref bibliographic query and one OpenAlex search,
  3. compares the best candidate with the citation field by field,
  4. sets item["auto"]["status"] to strong_match / candidate / no_hit / doi_conflict /
     doi_unresolved and, for strong_match only, item["auto"]["suggested_grade"] = "C".
Each API call is logged in item["searches"] and counts toward the 15-search cap.
Nothing is graded here: grading is done with grade.py after a human/Claude review.
Re-running only touches items that are still "pending" unless --items is given.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from refcheck_common import (  # noqa: E402
    SEARCH_CAP, die, first_surname, load_json, norm, now_iso, ratio, save_json, title_in_text,
    tokens, volume_pages, years_in,
)

UA = "paper-refcheck/1.0 (Claude Code skill; https://github.com/)"


def http_json(url: str, accept: str = "application/json", timeout: int = 40):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r), None
    except urllib.error.HTTPError as e:
        return None, f"HTTP {e.code}"
    except Exception as e:  # noqa: BLE001
        return None, type(e).__name__ + ": " + str(e)[:120]


# ---------- record normalisation ----------

def rec_from_csl(w: dict, system: str) -> dict:
    issued = (w.get("issued") or {}).get("date-parts") or [[None]]
    year = issued[0][0] if issued and issued[0] else None
    if year is None:
        for k in ("published-print", "published-online", "created"):
            dp = (w.get(k) or {}).get("date-parts")
            if dp and dp[0]:
                year = dp[0][0]
                break
    def first(v):
        if isinstance(v, list):
            return v[0] if v else ""
        return v or ""
    title = first(w.get("title"))
    cont = first(w.get("container-title")) or first(w.get("short-container-title"))
    authors = []
    for a in w.get("author") or []:
        fam = a.get("family") or a.get("name") or ""
        if fam:
            authors.append(fam if not a.get("given") else f"{fam} {a['given']}")
    return {
        "system": system,
        "doi": (w.get("DOI") or "").lower() or None,
        "title": title,
        "subtitle": " ".join(w.get("subtitle") or []) if isinstance(w.get("subtitle"), list) else (w.get("subtitle") or ""),
        "authors": authors,
        "container": cont,
        "publisher": w.get("publisher") or "",
        "year": year,
        "volume": w.get("volume"),
        "issue": w.get("issue"),
        "pages": w.get("page"),
        "article_number": w.get("article-number"),
        "type": w.get("type"),
        "url": w.get("URL"),
    }


def rec_from_openalex(w: dict) -> dict:
    b = w.get("biblio") or {}
    src = ((w.get("primary_location") or {}).get("source") or {})
    pages = None
    if b.get("first_page"):
        pages = b["first_page"] + (f"-{b['last_page']}" if b.get("last_page") and b["last_page"] != b["first_page"] else "")
    return {
        "system": "openalex",
        "doi": (w.get("doi") or "").replace("https://doi.org/", "").lower() or None,
        "title": w.get("title") or w.get("display_name") or "",
        "subtitle": "",
        "authors": [a["author"]["display_name"] for a in (w.get("authorships") or []) if a.get("author")],
        "container": src.get("display_name") or "",
        "publisher": src.get("host_organization_name") or "",
        "year": w.get("publication_year"),
        "volume": b.get("volume"),
        "issue": b.get("issue"),
        "pages": pages,
        "article_number": None,
        "type": w.get("type"),
        "url": w.get("id"),
    }


def fmt(r: dict) -> str:
    au = ", ".join(r["authors"][:6]) + (" et al." if len(r["authors"]) > 6 else "")
    loc = " ".join(x for x in [
        f"v{r['volume']}" if r.get("volume") else "",
        f"i{r['issue']}" if r.get("issue") else "",
        f"p{r['pages']}" if r.get("pages") else "",
        f"art{r['article_number']}" if r.get("article_number") else "",
    ] if x)
    return f"{r['title'][:140]} | {au} | {r['container'] or r['publisher']} | {loc} | {r['year']} | {r['type']} | DOI {r['doi']}"


# ---------- comparison ----------

def compare(text: str, r: dict) -> dict:
    full_title = (r["title"] + " " + r.get("subtitle", "")).strip()
    tm = max(title_in_text(r["title"], text), title_in_text(full_title, text) if r.get("subtitle") else 0)
    yrs = years_in(text)
    ym = "unknown" if not yrs or not r["year"] else ("match" if r["year"] in yrs else "near" if any(abs(r["year"] - y) == 1 for y in yrs) else "mismatch")
    sn = norm(first_surname(text))
    am = "unknown"
    if sn and r["authors"]:
        au_norm = norm(" ".join(r["authors"]))
        am = "match" if sn in au_norm else "mismatch"
    cited = volume_pages(text)
    loc = "unknown"
    checks = []
    if r.get("volume") and cited.get("volume"):
        checks.append(str(r["volume"]) == cited["volume"])
    if r.get("pages") and cited.get("first_page"):
        checks.append(str(r["pages"]).split("-")[0].lstrip("0") == cited["first_page"].lstrip("0"))
    if r.get("article_number") and cited.get("article_number"):
        checks.append(str(r["article_number"]) == cited["article_number"])
    if checks:
        loc = "match" if all(checks) else "mismatch"
    cm = "unknown"
    if r["container"]:
        cm = "match" if title_in_text(r["container"], text) >= 0.6 or ratio(r["container"], text) > 0.3 else "unknown"
    return {"title": round(tm, 2), "authors": am, "year": ym, "location": loc, "container": cm}


def classify(cmp: dict) -> str:
    t = cmp["title"]
    strong_support = cmp["authors"] == "match" or cmp["location"] == "match"
    if t >= 0.85 and cmp["year"] in ("match", "near") and strong_support and cmp["location"] != "mismatch":
        return "strong_match"
    if t >= 0.5:
        return "candidate"
    return "no_hit"


def parse_items(spec: str | None, all_nos: list[int]) -> set[int]:
    if not spec:
        return set(all_nos)
    out = set()
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            out.update(range(int(a), int(b) + 1))
        elif part:
            out.add(int(part))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("refs")
    ap.add_argument("--out", required=True)
    ap.add_argument("--items")
    ap.add_argument("--sleep", type=float, default=1.0)
    ap.add_argument("--no-openalex", action="store_true")
    ap.add_argument("--mailto", default="", help="optional contact e-mail passed to Crossref/OpenAlex as the polite-pool mailto parameter")
    a = ap.parse_args()

    if os.path.exists(a.out):
        data = load_json(a.out)
    else:
        data = load_json(a.refs)
        data["created_at"] = now_iso()
    items = data["items"]
    wanted = parse_items(a.items, [it["no"] for it in items])
    polite = f"&mailto={urllib.parse.quote(a.mailto)}" if a.mailto else ""

    counts: dict[str, int] = {}
    for it in items:
        if it["no"] not in wanted or (not a.items and it.get("status") not in (None, "pending")):
            continue
        it.setdefault("searches", [])
        text = it["text"]
        auto = {"ran_at": now_iso(), "doi_check": None, "candidates": [], "best": None, "compare": None,
                "status": None, "suggested_grade": None, "notes": []}

        def log(system, query, result, note=""):
            it["searches"].append({"system": system, "query": query[:200], "result": result, "by": "resolve_script", "at": now_iso(), **({"note": note} if note else {})})

        # 1. DOI
        if it.get("doi"):
            doi = it["doi"]
            w, err = http_json("https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="") + ("?" + polite[1:] if polite else ""))
            rec = rec_from_csl(w["message"], "doi") if w and "message" in w else None
            if rec is None:
                w2, err2 = http_json("https://doi.org/" + urllib.parse.quote(doi, safe="/"), accept="application/vnd.citationstyles.csl+json")
                rec = rec_from_csl(w2, "doi") if w2 and isinstance(w2, dict) and w2.get("title") else None
                err = err2 if rec is None else None
            if rec:
                cmp = compare(text, rec)
                auto["doi_check"] = {"resolved": True, "record": rec, "compare": cmp}
                log("doi", doi, "hit" if cmp["title"] >= 0.5 else "mismatch", fmt(rec))
                if cmp["title"] < 0.5:
                    auto["status"] = "doi_conflict"
                    auto["notes"].append("DOI resolves to a record whose title does not match the citation: check the original for a line-break/typo, then treat as link_status wrong_work if it really is a different work.")
            else:
                auto["doi_check"] = {"resolved": False, "error": err}
                log("doi", doi, "no_hit", err or "")
                auto["status"] = "doi_unresolved"
                auto["notes"].append("DOI did not resolve (link_status broken): confirm the work by other routes; a broken DOI alone is not F.")
            time.sleep(a.sleep)

        # 2. Crossref bibliographic query
        q = re.sub(r"https?://\S+", " ", text)
        q = re.sub(r"\s+", " ", q)[:300]
        w, err = http_json("https://api.crossref.org/works?rows=3&query.bibliographic=" + urllib.parse.quote(q) + polite)
        cands = []
        if w and "message" in w:
            for item in w["message"].get("items", []):
                r = rec_from_csl(item, "crossref")
                r["compare"] = compare(text, r)
                cands.append(r)
            log("crossref", q, "hit" if any(c["compare"]["title"] >= 0.5 for c in cands) else "no_hit")
        else:
            log("crossref", q, "blocked", err or "")
        time.sleep(a.sleep)

        # 3. OpenAlex (skip for Chinese-script items: coverage is poor, CNKI routine follows)
        if not a.no_openalex and it.get("lang") != "zh":
            w, err = http_json("https://api.openalex.org/works?per-page=3&search=" + urllib.parse.quote(q[:250]) + polite)
            if w and "results" in w:
                for item in w["results"]:
                    r = rec_from_openalex(item)
                    r["compare"] = compare(text, r)
                    cands.append(r)
                log("openalex", q, "hit" if any(c["compare"]["title"] >= 0.5 for c in cands if c["system"] == "openalex") else "no_hit")
            else:
                log("openalex", q, "blocked", err or "")
            time.sleep(a.sleep)

        cands.sort(key=lambda c: (c["compare"]["title"], c["compare"]["authors"] == "match", c["compare"]["year"] == "match"), reverse=True)
        auto["candidates"] = [{k: v for k, v in c.items()} for c in cands[:5]]
        best = None
        if auto["doi_check"] and auto["doi_check"].get("resolved") and auto["doi_check"]["compare"]["title"] >= 0.5:
            best = auto["doi_check"]["record"] | {"compare": auto["doi_check"]["compare"]}
        elif cands:
            best = cands[0]
        if best:
            auto["best"] = {k: v for k, v in best.items() if k != "compare"}
            auto["compare"] = best["compare"]
            if auto["status"] is None:
                auto["status"] = classify(best["compare"])
            if auto["status"] == "strong_match":
                c = best["compare"]
                if c["location"] == "mismatch" or c["authors"] == "mismatch" or c["year"] == "mismatch":
                    auto["status"] = "candidate"
                else:
                    auto["suggested_grade"] = "C"
        elif auto["status"] is None:
            auto["status"] = "no_hit"
        if it.get("lang") == "zh":
            auto["notes"].append("Chinese-script reference: run the single CNKI search (cnki_search.py) before any other manual step.")
        if it.get("lang") == "ko" and auto["status"] in ("no_hit", "candidate"):
            auto["notes"].append("Korean reference: Crossref/OpenAlex coverage is partial; KCI/RISS/국회도서관/국립중앙도서관 routes come next.")

        it["auto"] = auto
        it["status"] = "auto_done"
        counts[auto["status"]] = counts.get(auto["status"], 0) + 1
        print(f"{it['no']:>3}. {auto['status']:<14} {('-> ' + fmt(best))[:150] if best else ''}")
        save_json(a.out, data)

    data["resolved_at"] = now_iso()
    save_json(a.out, data)
    print("\nauto status:", ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) or "nothing processed")
    print(f"searches used so far: {sum(len(it.get('searches', [])) for it in items)} (cap {SEARCH_CAP} per item)")
    print(f"written -> {a.out}\nNext: python grade.py {a.out} show --status strong_match  (review), then grade.py accept-auto / set")


if __name__ == "__main__":
    main()
