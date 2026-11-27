"""Shared helpers for the paper-refcheck scripts (stdlib only)."""
from __future__ import annotations

import datetime as _dt
import difflib
import json
import os
import re
import sys
import unicodedata

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SEARCH_CAP = 15
GRADES = ("C", "B", "F", "U")
AREAS = ("제목", "저자", "자료유형", "출처", "연도", "권호쪽수")
F_BASIS = ("not_found", "direct_conflict", "two_area_errors", "identity_change")
U_BASIS = ("exhausted", "no_candidate", "non_scholarly", "access_limited")
LINK_STATUS = ("none", "ok", "broken", "wrong_work")
SYSTEMS = (
    "doi", "crossref", "openalex", "scholar", "kci", "riss", "nanet", "nl",
    "pubmed", "cnki", "publisher", "journal_site", "repository", "websearch",
    "site_search", "news_site", "fetch", "other",
)
RESULTS = ("hit", "no_hit", "blocked", "mismatch")

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s\"'<>\]\)]+)", re.I)
URL_RE = re.compile(r"https?://[^\s\"'<>\]\)]+", re.I)
YEAR_RE = re.compile(r"(?<!\d)((?:1[89]|20)\d{2})[a-z]?(?!\d)")
PMID_RE = re.compile(r"PMID[:\s]*(\d{5,9})", re.I)


def now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_json(path: str):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def save_json(path: str, data) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def clean_doi(doi: str | None) -> str | None:
    if not doi:
        return None
    d = doi.strip().rstrip(".,;:")
    d = re.sub(r"^(?:https?://)?(?:dx\.)?doi\.org/", "", d, flags=re.I)
    d = re.sub(r"^doi:\s*", "", d, flags=re.I)
    return d or None


_JA_PUBLISHERS = r"(岩波書店|有斐閣|東京大學出版會|東京大学出版会|弘文堂|日本評論社|法律文化社|一粒社|成文堂|信山社|商事法務|ぎょうせい|講談社|中央公論|判例百選|ジュリスト|法學協會雜誌|民商法雜誌)"


def detect_lang(text: str) -> str:
    """Rough script detection: ko / zh / ja / en / mixed."""
    hangul = len(re.findall(r"[가-힣]", text))
    kana = len(re.findall(r"[぀-ヿ]", text))
    cjk = len(re.findall(r"[一-鿿]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    total = hangul + kana + cjk + latin or 1
    if kana >= 1 and cjk >= 2 and hangul == 0:
        return "ja"
    if cjk >= 2 and hangul == 0 and re.search(_JA_PUBLISHERS, text):
        return "ja"
    if hangul / total >= 0.15:
        return "ko"
    if cjk / total >= 0.25:
        return "zh"
    if latin / total >= 0.6:
        return "en"
    return "mixed"


_SIMPLIFIED = set("国学时发经术业产术会电图书馆与门长开关语说认识这为么对从队员见观觉览让计设课")
_TRADITIONAL = set("國學時發經術業產會電圖書館與門長開關語說認識這為麼對從隊員見觀覺覽讓計設課")


def zh_variant(text: str) -> str:
    s = sum(1 for ch in text if ch in _SIMPLIFIED)
    t = sum(1 for ch in text if ch in _TRADITIONAL)
    if s > t:
        return "simplified"
    if t > s:
        return "traditional"
    return "unknown"


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").lower()
    s = "".join(ch for ch in s if not unicodedata.combining(ch))  # Kjellén -> kjellen
    s = unicodedata.normalize("NFKC", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def tokens(s: str) -> list[str]:
    out = []
    for tok in norm(s).split():
        if re.fullmatch(r"[一-鿿가-힣]+", tok) and len(tok) > 2:
            out.extend(tok[i:i + 2] for i in range(len(tok) - 1))
        else:
            out.append(tok)
    return out


def title_in_text(title: str, text: str) -> float:
    """Fraction of the candidate title's tokens that occur in the reference text."""
    tt = [t for t in tokens(title) if len(t) > 1]
    if not tt:
        return 0.0
    bag = set(tokens(text))
    return sum(1 for t in tt if t in bag) / len(tt)


def ratio(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()


def years_in(text: str) -> list[int]:
    return [int(y) for y in YEAR_RE.findall(text)]


def first_surname(text: str) -> str:
    """Best-effort first author's surname from a raw reference string."""
    t = text.strip()
    t = re.sub(r"^\s*(?:\[\d+\]|\d+[.)]|\(\d+\))\s*", "", t)
    m = re.match(r"([A-Z][A-Za-z'\-]+)\s*,", t)
    if m:
        return m.group(1)
    m = re.match(r"([가-힣]{2,4})", t)
    if m:
        return m.group(1)
    m = re.match(r"([一-鿿]{1,2})", t)
    if m:
        return m.group(1)
    m = re.match(r"([A-Z][A-Za-z'\-]+)", t)
    return m.group(1) if m else ""


def volume_pages(text: str) -> dict:
    out = {}
    m = re.search(r"(?<![\d.])(\d{1,4})\s*\(\s*(\d{1,4}(?:[-–/]\d{1,4})?)\s*\)", text)
    if m:
        out["volume"], out["issue"] = m.group(1), m.group(2)
    m = re.search(r"(?<![\d.])(\d{1,5})\s*[-–~]\s*(\d{1,5})(?!\d)", text)
    if m and int(m.group(1)) < int(m.group(2)):
        out["first_page"], out["last_page"] = m.group(1), m.group(2)
    m = re.search(r"\b(e?\d{5,7})\b(?!\s*[-–])", text)
    if m and "first_page" not in out:
        out["article_number"] = m.group(1)
    return out


def paper_verdict(grades: list[str]) -> str:
    g = [x for x in grades if x]
    if g.count("F") >= 1 or g.count("B") >= 3:
        return "의심 검토 대상"
    if g.count("U") >= 1 or len(g) < len(grades):
        return "판단 보류"
    return "의심 기준 미해당"


def die(msg: str, code: int = 2) -> None:
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(code)
