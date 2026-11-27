"""Extract the reference list of a paper into refs.json.

Usage:
  python -X utf8 -I extract_refs.py <input> --out <workdir>/refs.json [--format auto|html|pdf|text]
         [--source-label "<paper title or URL>"] [--start N] [--pages a-b]

<input> is a saved HTML page, a PDF, or a plain-text file (one reference per line
or per numbered entry). The script never fetches the network; download the page
or PDF first (with curl, the WebFetch tool or the browser) into an empty directory.

Output: a JSON file with every reference ("items"), each carrying its number,
the verbatim text, DOI/URL/PMID if present, the detected script (ko/zh/ja/en/mixed),
and status "pending". Always eyeball the output: merged or split entries must be
fixed by hand before the lookup stage (edit the JSON, keep "no" unique).
"""
from __future__ import annotations

import argparse
import html as _html
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from refcheck_common import (  # noqa: E402
    DOI_RE, PMID_RE, URL_RE, clean_doi, detect_lang, now_iso, save_json, zh_variant, die,
)

HEADINGS = r"(references?|reference\s+list|bibliography|works\s+cited|literature\s+cited|참\s*고\s*문\s*헌|參\s*考\s*文\s*獻|参\s*考\s*文\s*献|引用文献|문헌)"
NUM_START = re.compile(r"^\s*(?:\[(\d{1,3})\]|(\d{1,3})[.)]\s|\((\d{1,3})\)\s)")
END_HEADINGS = re.compile(r"^\s*(appendix|appendices|부\s*록|abstract|초\s*록|acknowledg|감사의\s*글|table\s+\d|figure\s+\d|저자\s*소개|about\s+the\s+authors?)", re.I)


def strip_tags(s: str) -> str:
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>|</tr>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = _html.unescape(s)
    return s


def from_html(raw: str) -> list[str]:
    # 1) JATS / journal-site reference lists
    pats = [
        r'(?is)<(?:li|div)[^>]*class="[^"]*(?:ref-item|ref-list-item|reference|citation|c-article-references__item|row)[^"]*"[^>]*>(.*?)</(?:li|div)>',
        r'(?is)<li[^>]*id="[^"]*(?:ref|cit|B)\d+[^"]*"[^>]*>(.*?)</li>',
    ]
    anchor = re.search(r'(?is)(ref-list|references|wrapper-references|c-article-references|bibliography)', raw)
    sec = raw[anchor.start():] if anchor else raw
    for p in pats:
        rows = re.findall(p, sec)
        items = []
        for r in rows:
            t = re.sub(r"\s+", " ", strip_tags(r)).strip()
            if len(t) >= 25 and (re.search(r"(19|20)\d{2}", t) or "http" in t):
                items.append(t)
        if len(items) >= 5:
            return dedupe(items)
    # 2) fall back to text heuristics on the whole page
    return from_text(strip_tags(raw))


def dedupe(items: list[str]) -> list[str]:
    seen, out = set(), []
    for t in items:
        k = re.sub(r"\W+", "", t.lower())[:120]
        if k in seen:
            continue
        seen.add(k)
        out.append(t)
    return out


def pdf_text(path: str, pages: str | None) -> str:
    rng = None
    if pages:
        a, _, b = pages.partition("-")
        rng = (int(a), int(b or a))
    try:
        import pypdf  # type: ignore
        rd = pypdf.PdfReader(path)
        sel = range(len(rd.pages)) if not rng else range(rng[0] - 1, min(rng[1], len(rd.pages)))
        return "\n\f".join((rd.pages[i].extract_text() or "") for i in sel)
    except ImportError:
        pass
    try:
        import fitz  # type: ignore  (PyMuPDF)
        doc = fitz.open(path)
        sel = range(len(doc)) if not rng else range(rng[0] - 1, min(rng[1], len(doc)))
        return "\n\f".join(doc[i].get_text() for i in sel)
    except ImportError:
        pass
    try:
        from pdfminer.high_level import extract_text  # type: ignore
        return extract_text(path, page_numbers=None if not rng else list(range(rng[0] - 1, rng[1])))
    except ImportError:
        pass
    if sys.flags.no_user_site and sys.version_info >= (3, 11):
        # `-I` hides user-site packages (pip install --user). Re-run once with -E -P, which still
        # ignores PYTHONPATH and the current directory, but can see the user's own site-packages.
        import subprocess
        args = [sys.executable, "-X", "utf8", "-E", "-P", os.path.abspath(__file__)] + sys.argv[1:]
        print("(PDF library not visible under -I; re-running with -E -P)", file=sys.stderr)
        sys.exit(subprocess.call(args))
    die("no PDF library found. Install one: pip install pypdf   (or pymupdf / pdfminer.six)")


def locate_reference_section(text: str) -> str:
    lines = text.splitlines()
    idx = None
    for i, ln in enumerate(lines):
        s = ln.strip()
        if len(s) <= 40 and re.fullmatch(r"(?i)(?:[ivx\d.]+\s*)?" + HEADINGS + r"\s*[:.]?", s):
            idx = i  # keep the LAST heading (body text may mention "References" earlier)
    if idx is None:
        return text
    body = lines[idx + 1:]
    out = []
    for ln in body:
        if END_HEADINGS.match(ln) and out and len(out) > 5:
            break
        out.append(ln)
    return "\n".join(out)


LINE_END = re.compile(r"(?:(?:1[89]|20)\d{2}[a-z]?\s*[.)]?\s*(?:\d{1,2}\s*\.?)?|\.|\d{1,5}|\)|\]|p+\.?\s*\d+(?:[-–]\d+)?\.?)\s*$")


def split_entries(text: str, one_per_line: bool = False) -> list[str]:
    text = text.replace("\f", "\n")
    lines = [re.sub(r"[ \t]+", " ", ln).rstrip() for ln in text.splitlines()]
    lines = [ln for ln in lines if ln.strip() and not re.fullmatch(r"\s*-?\s*\d{1,4}\s*-?\s*", ln)]
    numbered = sum(1 for ln in lines if NUM_START.match(ln))
    items: list[str] = []
    complete = sum(1 for ln in lines if LINE_END.search(ln) and len(ln) > 20)
    if one_per_line or (numbered < 3 and lines and complete / len(lines) >= 0.7):
        # pasted list: one reference per line (continuation lines are rare and short)
        cur = ""
        for ln in lines:
            s = ln.strip()
            if cur and not LINE_END.search(cur) and len(s) < 60 and not NUM_START.match(s):
                cur = cur + " " + s
            else:
                if cur:
                    items.append(cur)
                cur = s
        if cur:
            items.append(cur)
    elif numbered >= max(5, len(lines) // 8):
        cur = ""
        for ln in lines:
            if NUM_START.match(ln):
                if cur:
                    items.append(cur)
                cur = ln.strip()
            else:
                cur = (cur + " " + ln.strip()).strip() if cur else ln.strip()
        if cur:
            items.append(cur)
    else:
        # author-year style: a new entry starts with a surname/Hangul/CJK and the previous line ends an entry
        cur = ""
        for ln in lines:
            s = ln.strip()
            starts_new = bool(re.match(r"^(?:[A-ZÀ-ÖØ-Þ][\w'\-]+,|[가-힣]{2,5}[\s,(·ㆍ/․]|[一-鿿]{1,4}[\s,(（、/・])", s))
            ends_prev = bool(re.search(r"(?:\.\s*$|\d{1,5}\s*$|\)\s*$|\]\s*$|[가-힣]\.\s*$)", cur))
            if cur and starts_new and ends_prev:
                items.append(cur)
                cur = s
            else:
                cur = (cur + " " + s).strip()
        if cur:
            items.append(cur)
    out = []
    for t in items:
        t = re.sub(r"(?<=[A-Za-z])-\s+(?=[a-z])", "", t)  # de-hyphenate line breaks
        t = re.sub(r"\s+", " ", t).strip()
        if len(t) >= 20:
            out.append(t)
    return out


def from_text(text: str) -> list[str]:
    return split_entries(locate_reference_section(text))


def build_items(raw_items: list[str], start: int) -> list[dict]:
    items = []
    for i, t in enumerate(raw_items):
        m = NUM_START.match(t)
        no = int(next(g for g in m.groups() if g)) if m else start + i
        body = t[m.end():].strip() if m else t
        doi_m = DOI_RE.search(body)
        url_m = URL_RE.search(body)
        pm = PMID_RE.search(body)
        lang = detect_lang(body)
        item = {
            "no": no,
            "text": body,
            "doi": clean_doi(doi_m.group(1)) if doi_m else None,
            "url": url_m.group(0).rstrip(".,;") if url_m else None,
            "pmid": pm.group(1) if pm else None,
            "lang": lang,
            "status": "pending",
        }
        if lang == "zh":
            item["zh_variant"] = zh_variant(body)
        items.append(item)
    # renumber duplicates / out-of-order numbers but keep the original label
    seen = set()
    for i, it in enumerate(items):
        if it["no"] in seen:
            it["label"] = str(it["no"])
            it["no"] = max(seen) + 1
        seen.add(it["no"])
    return items


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input")
    ap.add_argument("--out", required=True)
    ap.add_argument("--format", choices=["auto", "html", "pdf", "text"], default="auto")
    ap.add_argument("--source-label", default="")
    ap.add_argument("--start", type=int, default=1, help="first number when entries are unnumbered")
    ap.add_argument("--pages", help="PDF page range a-b to read (1-based), e.g. 12-15")
    ap.add_argument("--one-per-line", action="store_true", help="text input: treat every line as one reference")
    a = ap.parse_args()

    fmt = a.format
    if fmt == "auto":
        ext = os.path.splitext(a.input)[1].lower()
        fmt = "pdf" if ext == ".pdf" else "html" if ext in (".html", ".htm", ".xml") else "text"
    if fmt == "pdf":
        raw_items = from_text(pdf_text(a.input, a.pages))
    else:
        with open(a.input, encoding="utf-8", errors="replace") as fh:
            raw = fh.read()
        if fmt == "html":
            raw_items = from_html(raw)
        elif a.one_per_line:
            raw_items = split_entries(raw, one_per_line=True)
        elif not re.search(r"(?im)^\s*" + HEADINGS + r"\s*$", raw):
            raw_items = split_entries(raw)
        else:
            raw_items = from_text(raw)

    items = build_items(raw_items, a.start)
    # Hanja-only items inside a mostly-Korean list may be Korean works written in Hanja
    if sum(1 for it in items if it["lang"] == "ko") > len(items) / 2:
        for it in items:
            if it["lang"] == "zh":
                it["lang_note"] = "Hanja item in a Korean list: may be a Korean work in Hanja (RISS/국립중앙도서관 first); run the CNKI routine only if the publisher/journal looks Chinese"
    if not items:
        die("no references found. Save the reference section as plain text (one entry per line) and rerun with --format text")
    data = {
        "source": a.source_label or os.path.basename(a.input),
        "input_file": os.path.abspath(a.input),
        "extracted_at": now_iso(),
        "search_cap": 15,
        "items": items,
    }
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    save_json(a.out, data)
    langs = {}
    for it in items:
        langs[it["lang"]] = langs.get(it["lang"], 0) + 1
    print(f"extracted {len(items)} references -> {a.out}")
    if len(items) < 3:
        print("WARNING: very few items. The reference heading may not have been found: pass --pages a-b for the "
              "reference pages, or save the reference section as text and rerun with --format text --one-per-line.")
    print("by script:", ", ".join(f"{k} {v}" for k, v in sorted(langs.items())),
          "| with DOI:", sum(1 for it in items if it["doi"]), "| with URL:", sum(1 for it in items if it["url"]))
    for it in items:
        flag = " [zh->CNKI]" if it["lang"] == "zh" else ""
        print(f"{it['no']:>3}. {it['text'][:120]}{'…' if len(it['text']) > 120 else ''}{flag}")
    print("\nCheck for merged/split entries before running resolve_refs.py.")


if __name__ == "__main__":
    main()
