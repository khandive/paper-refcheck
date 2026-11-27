"""Record searches and grades in work.json, enforcing the 15-search cap and the grading rules.

Usage (always one literal call per invocation):
  python -X utf8 -I grade.py <work.json> status
  python -X utf8 -I grade.py <work.json> show [--item N] [--status candidate|no_hit|strong_match|...] [--pending] [--graded]
  python -X utf8 -I grade.py <work.json> search N --system kci --query "저자 핵심어 site:kci.go.kr" --result hit|no_hit|blocked|mismatch [--note "..."]
  python -X utf8 -I grade.py <work.json> set N --grade C|B|F|U [--areas 제목,저자,자료유형,출처,연도,권호쪽수]
         [--f-basis not_found|direct_conflict|two_area_errors|identity_change] [--u-basis exhausted|no_candidate|non_scholarly|access_limited]
         [--link none|ok|broken|wrong_work] [--matched "actual record"] --reason "..."
  python -X utf8 -I grade.py <work.json> accept-auto [--items 1,4-9]      # C for reviewed strong_match items
  python -X utf8 -I grade.py <work.json> unset N

Rules enforced:
  * at most 15 searches per reference (script + manual); the 16th is refused -> grade U exhausted
  * F needs --f-basis; two_area_errors needs >= 2 areas; identity_change/direct_conflict need >= 1 area or --link wrong_work
  * B needs exactly 1 area; C allows 0 areas; U needs --u-basis
  * --reason is mandatory (>= 15 characters) and should name the record compared and the areas that differ
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from refcheck_common import (  # noqa: E402
    AREAS, F_BASIS, GRADES, LINK_STATUS, RESULTS, SEARCH_CAP, SYSTEMS, U_BASIS, die, load_json,
    now_iso, paper_verdict, save_json,
)


def get_item(data, no: int):
    for it in data["items"]:
        if it["no"] == no:
            return it
    die(f"item {no} not found")


def used(it) -> int:
    return len(it.get("searches", []))


def print_item(it, full=True):
    g = it.get("grade") or {}
    print(f"\n#{it['no']}  [{it.get('status')}]  lang={it.get('lang')}  searches={used(it)}/{SEARCH_CAP}"
          + (f"  GRADE={g.get('grade')}" if g else ""))
    print("  text:", it["text"])
    if it.get("doi"):
        print("  doi:", it["doi"])
    if it.get("url"):
        print("  url:", it["url"])
    auto = it.get("auto") or {}
    if auto:
        print(f"  auto: {auto.get('status')}  suggested={auto.get('suggested_grade')}")
        if auto.get("best"):
            b = auto["best"]
            print(f"  best: {b.get('title')} | {', '.join(b.get('authors') or [])[:120]} | {b.get('container') or b.get('publisher')} | v{b.get('volume')} i{b.get('issue')} p{b.get('pages')} {b.get('article_number') or ''} | {b.get('year')} | {b.get('type')} | DOI {b.get('doi')}")
            print("  compare:", auto.get("compare"))
        if full:
            for c in (auto.get("candidates") or [])[1:4]:
                print(f"  cand: {c.get('title')[:100]} | {', '.join(c.get('authors') or [])[:60]} | {c.get('container')} | {c.get('year')} | DOI {c.get('doi')}  ({c['compare']})")
        for n in auto.get("notes") or []:
            print("  note:", n)
    if full:
        for s in it.get("searches", []):
            print(f"  search[{s.get('by', '')}] {s['system']} | {s['query'][:110]} | {s['result']}" + (f" | {s['note'][:100]}" if s.get("note") else ""))
    if g:
        print(f"  grade: {g['grade']} areas={g.get('areas')} f_basis={g.get('f_basis')} u_basis={g.get('u_basis')} link={g.get('link_status')}")
        if g.get("matched"):
            print("  matched:", g["matched"])
        print("  reason:", g.get("reason"))


def cmd_status(data, a):
    items = data["items"]
    grades = [((it.get("grade") or {}).get("grade")) for it in items]
    cnt = {g: grades.count(g) for g in GRADES}
    pending = [it["no"] for it in items if not it.get("grade")]
    auto_cnt = {}
    for it in items:
        s = (it.get("auto") or {}).get("status") or it.get("status")
        auto_cnt[s] = auto_cnt.get(s, 0) + 1
    print(f"source: {data.get('source')}")
    print(f"items: {len(items)}  graded: {len(items) - len(pending)}  pending: {len(pending)}")
    print("grades:", "  ".join(f"{g} {n}" for g, n in cnt.items()))
    print("auto/status:", ", ".join(f"{k} {v}" for k, v in sorted(auto_cnt.items(), key=lambda x: str(x[0]))))
    print("searches used:", sum(used(it) for it in items), " items at cap:", [it["no"] for it in items if used(it) >= SEARCH_CAP])
    if pending:
        print("pending:", ", ".join(str(n) for n in pending))
    if not pending:
        print("paper verdict:", paper_verdict(grades))


def cmd_show(data, a):
    for it in data["items"]:
        if a.item is not None and it["no"] != a.item:
            continue
        if a.status and (it.get("auto") or {}).get("status") != a.status:
            continue
        if a.pending and it.get("grade"):
            continue
        if a.graded and not it.get("grade"):
            continue
        print_item(it, full=(a.item is not None) or not (a.status or a.pending or a.graded))


def cmd_search(data, a):
    it = get_item(data, a.item)
    if a.system not in SYSTEMS:
        die(f"--system must be one of {SYSTEMS}")
    if a.result not in RESULTS:
        die(f"--result must be one of {RESULTS}")
    if used(it) >= SEARCH_CAP:
        die(f"item {a.item} already has {used(it)} searches: the cap is {SEARCH_CAP}. Do not search again; grade U with --u-basis exhausted (or F/B/C if the evidence already collected supports it).")
    it.setdefault("searches", []).append({"system": a.system, "query": a.query, "result": a.result, "by": "manual", "at": now_iso(), **({"note": a.note} if a.note else {})})
    save_json(a.work, data)
    print(f"recorded search {used(it)}/{SEARCH_CAP} for item {a.item}: {a.system} | {a.result}")


def validate_grade(it, grade, areas, f_basis, u_basis, link, reason):
    if grade not in GRADES:
        die(f"--grade must be one of {GRADES}")
    bad = [x for x in areas if x not in AREAS]
    if bad:
        die(f"unknown areas {bad}; use {AREAS}")
    if len(reason or "") < 15:
        die("--reason is required (>= 15 characters): name the record compared and what differs")
    if link and link not in LINK_STATUS:
        die(f"--link must be one of {LINK_STATUS}")
    if grade == "F":
        if f_basis not in F_BASIS:
            die(f"F needs --f-basis one of {F_BASIS}")
        if f_basis == "two_area_errors" and len(areas) < 2:
            die("two_area_errors needs at least 2 --areas")
        if f_basis == "identity_change" and len(areas) < 1:
            die("identity_change needs the replaced area in --areas")
        if f_basis == "direct_conflict" and link != "wrong_work" and len(areas) < 1:
            die("direct_conflict needs --link wrong_work (or the conflicting area in --areas)")
        if f_basis == "not_found" and used(it) < 2:
            die("not_found needs searches in at least 2 systems recorded for this item")
    if grade == "B" and len(areas) != 1:
        die("B needs exactly one area in --areas (two or more significant areas is F; none is C)")
    if grade == "U" and u_basis not in U_BASIS:
        die(f"U needs --u-basis one of {U_BASIS}")
    if grade == "U" and u_basis == "exhausted" and used(it) < SEARCH_CAP:
        die(f"u-basis exhausted requires {SEARCH_CAP} searches; this item has {used(it)}. Use no_candidate / access_limited / non_scholarly, or keep searching.")
    if link == "wrong_work" and grade != "F":
        die("link_status wrong_work is F (direct_conflict) by rule")


def cmd_set(data, a):
    it = get_item(data, a.item)
    areas = [x.strip() for x in (a.areas or "").split(",") if x.strip()]
    link = a.link or ("none" if not (it.get("doi") or it.get("url")) else None)
    validate_grade(it, a.grade, areas, a.f_basis, a.u_basis, link, a.reason)
    it["grade"] = {
        "grade": a.grade, "areas": areas, "f_basis": a.f_basis if a.grade == "F" else None,
        "u_basis": a.u_basis if a.grade == "U" else None, "link_status": link,
        "matched": a.matched, "reason": a.reason, "searches_used": used(it), "graded_at": now_iso(), "by": a.by,
    }
    it["status"] = "graded"
    save_json(a.work, data)
    print(f"item {a.item} -> {a.grade} (areas={areas}, searches {used(it)}/{SEARCH_CAP})")


def cmd_accept_auto(data, a):
    wanted = None
    if a.items:
        wanted = set()
        for part in a.items.split(","):
            if "-" in part:
                x, y = part.split("-", 1)
                wanted.update(range(int(x), int(y) + 1))
            elif part.strip():
                wanted.add(int(part))
    n = 0
    for it in data["items"]:
        auto = it.get("auto") or {}
        if it.get("grade") or auto.get("suggested_grade") != "C":
            continue
        if wanted is not None and it["no"] not in wanted:
            continue
        b, c = auto["best"], auto["compare"]
        matched = f"{b.get('title')} | {', '.join(b.get('authors') or [])[:150]} | {b.get('container') or b.get('publisher')} | v{b.get('volume')} i{b.get('issue')} p{b.get('pages') or b.get('article_number')} | {b.get('year')} | DOI {b.get('doi')}"
        reason = (f"{b.get('system', 'crossref')} record agrees with the citation: title {c['title']}, authors {c['authors']}, year {c['year']}, "
                  f"volume/pages {c['location']}; reviewed auto match")
        link = "ok" if (it.get("doi") and auto.get("doi_check", {}) and auto["doi_check"].get("resolved")) else ("none" if not (it.get("doi") or it.get("url")) else "ok")
        it["grade"] = {"grade": "C", "areas": [], "f_basis": None, "u_basis": None, "link_status": link, "matched": matched,
                       "reason": reason, "searches_used": used(it), "graded_at": now_iso(), "by": a.by}
        it["status"] = "graded"
        n += 1
        print(f"item {it['no']} -> C (auto strong_match accepted)")
    save_json(a.work, data)
    print(f"accepted {n} item(s)")


def cmd_unset(data, a):
    it = get_item(data, a.item)
    it.pop("grade", None)
    it["status"] = "auto_done" if it.get("auto") else "pending"
    save_json(a.work, data)
    print(f"item {a.item} grade removed")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    p = sub.add_parser("show"); p.add_argument("--item", type=int); p.add_argument("--status"); p.add_argument("--pending", action="store_true"); p.add_argument("--graded", action="store_true")
    p = sub.add_parser("search"); p.add_argument("item", type=int); p.add_argument("--system", required=True); p.add_argument("--query", required=True); p.add_argument("--result", required=True); p.add_argument("--note", default="")
    p = sub.add_parser("set"); p.add_argument("item", type=int); p.add_argument("--grade", required=True); p.add_argument("--areas", default=""); p.add_argument("--f-basis"); p.add_argument("--u-basis"); p.add_argument("--link"); p.add_argument("--matched", default=""); p.add_argument("--reason", required=True); p.add_argument("--by", default="claude")
    p = sub.add_parser("accept-auto"); p.add_argument("--items"); p.add_argument("--by", default="claude")
    p = sub.add_parser("unset"); p.add_argument("item", type=int)
    a = ap.parse_args()
    data = load_json(a.work)
    {"status": cmd_status, "show": cmd_show, "search": cmd_search, "set": cmd_set, "accept-auto": cmd_accept_auto, "unset": cmd_unset}[a.cmd](data, a)


if __name__ == "__main__":
    main()
