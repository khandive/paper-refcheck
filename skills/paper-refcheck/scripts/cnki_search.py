"""One CNKI (www.cnki.net) search attempt for a Chinese-script reference.

Usage:
  python -X utf8 -I cnki_search.py "<题名 or 作者 关键词>" [--work <work.json> --item N] [--no-fetch]

What it does
  1. Prints the CNKI search URLs for the query (mainland kns.cnki.net, overseas oversea.cnki.net,
     and CNKI Scholar for English-language records).
  2. Tries ONE plain GET of the mainland search page. CNKI normally answers scripts with a
     TLS/hostname error or a "安全验证" CAPTCHA page. The script never tries to solve or bypass
     that: it reports `blocked` and stops.
  3. If, and only if, a static result list comes back, it prints the first result titles/links.
  4. With --work/--item it records the attempt in work.json as system "cnki" (counts toward the cap).

When the result is `blocked`, the skill's fallback is ONE WebSearch:  "<题名>" site:cnki.net
(Google/Bing index CNKI abstract pages at kns.cnki.net/kcms2/article/abstract?...). Record that
search as system "cnki" too, so the whole CNKI routine costs at most 2 of the 15 searches.
"""
from __future__ import annotations

import argparse
import html
import os
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from refcheck_common import load_json, now_iso, save_json, SEARCH_CAP, die  # noqa: E402

UA = "Mozilla/5.0 (compatible; paper-refcheck/1.0)"


def urls(q: str) -> dict:
    e = urllib.parse.quote(q)
    return {
        "kns": f"https://kns.cnki.net/kns8s/defaultresult/index?kw={e}&korder=SU",
        "oversea": f"https://oversea.cnki.net/kns/defaultresult/index?kw={e}",
        "scholar": f"https://scholar.cnki.net/result?q={e}",
        "websearch_fallback": f'"{q}" site:cnki.net',
    }


def fetch_once(url: str) -> tuple[str, str]:
    """Returns (status, detail). status: blocked | hit | no_hit | error"""
    ctx = ssl.create_default_context()
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"})
    try:
        with urllib.request.urlopen(req, timeout=25, context=ctx) as r:
            final = r.geturl()
            body = r.read(400000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return ("blocked" if e.code in (403, 429) else "error"), f"HTTP {e.code}"
    except Exception as e:  # noqa: BLE001  (TLS hostname mismatch is the usual case)
        return "error", type(e).__name__ + ": " + str(e)[:140]
    if "/verify" in final or "安全验证" in body or "captcha" in body.lower():
        return "blocked", "CNKI returned a CAPTCHA (安全验证) page. Do not attempt to solve it."
    links = re.findall(r'href="(https?://kns\.cnki\.net/kcms2?/article/abstract\?[^"]+)"[^>]*>(.*?)</a>', body, flags=re.S)
    titles = [(re.sub(r"<[^>]+>", "", html.unescape(t)).strip(), u) for u, t in links]
    titles = [(t, u) for t, u in titles if t]
    if titles:
        return "hit", "\n".join(f"  - {t[:120]}  {u}" for t, u in titles[:5])
    return "no_hit", "page loaded but no static result list (results are rendered by script); treat as blocked for grading purposes"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("query")
    ap.add_argument("--work")
    ap.add_argument("--item", type=int)
    ap.add_argument("--no-fetch", action="store_true")
    a = ap.parse_args()
    u = urls(a.query.strip())
    print("CNKI search URLs:")
    for k, v in u.items():
        print(f"  {k:<19} {v}")
    status, detail = ("skipped", "fetch disabled") if a.no_fetch else fetch_once(u["kns"])
    if status == "error" and not a.no_fetch:
        status2, detail2 = fetch_once(u["oversea"])
        if status2 != "error":
            status, detail = status2, detail2
        else:
            detail = detail + " | oversea: " + detail2
    print(f"\nresult: {status}\n{detail}")
    if status in ("blocked", "error", "no_hit"):
        print(f"\nNext (counts as 1 search, system=cnki): WebSearch  {u['websearch_fallback']}")
        print("If the abstract page is indexed, open it with WebFetch and compare title/authors/source/year/volume/pages.")
    if a.work and a.item is not None:
        data = load_json(a.work)
        it = next((x for x in data["items"] if x["no"] == a.item), None) or die(f"item {a.item} not found")
        if len(it.get("searches", [])) >= SEARCH_CAP:
            die(f"item {a.item} is at the {SEARCH_CAP}-search cap; not recorded")
        rec = "blocked" if status in ("blocked", "error", "no_hit") else "hit"
        it.setdefault("searches", []).append({"system": "cnki", "query": a.query[:200], "result": rec, "by": "cnki_script",
                                              "at": now_iso(), "note": (detail.splitlines()[0])[:160]})
        save_json(a.work, data)
        print(f"\nrecorded in {a.work}: item {a.item} cnki | {rec} ({len(it['searches'])}/{SEARCH_CAP})")


if __name__ == "__main__":
    main()
