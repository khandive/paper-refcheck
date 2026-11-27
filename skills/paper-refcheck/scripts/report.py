"""Write the final report (Markdown + summary JSON) from work.json.

Usage:
  python -X utf8 -I report.py <work.json> --out <workdir>/report.md [--json <workdir>/summary.json] [--lang ko|en]

The report lists every reference with its grade, error areas, link status, searches
used and the reason, then the paper-level verdict:
  F >= 1 or B >= 3 -> 의심 검토 대상 / suspect, needs review
  else U >= 1       -> 판단 보류 / judgment withheld
  else              -> 의심 기준 미해당 / does not meet the suspicion criteria
Ungraded items make the verdict "판단 보류" and are listed so the run can be resumed.
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from refcheck_common import GRADES, load_json, now_iso, paper_verdict, save_json  # noqa: E402

LABEL = {
    "ko": {"C": "C 실재 확인", "B": "B 서지 오류", "F": "F 확인 불가·충돌", "U": "U 판단 보류", "none": "미판정"},
    "en": {"C": "C exists", "B": "B bibliographic error", "F": "F not verifiable / conflict", "U": "U withheld", "none": "ungraded"},
}
DISCLAIMER = {
    "ko": ("이 결과는 참고문헌 항목이 공개 서지 데이터베이스와 발행기관 자료에서 **확인되는지**를 기록한 것입니다. "
           "F는 '정해진 조회 절차 안에서 확인되지 않았거나 식별자가 다른 문헌을 가리킨다'는 뜻이며, 저자의 의도나 연구 부정에 대한 판단이 아닙니다. "
           "F·B 항목은 원문과 대조해 재확인한 뒤 활용하십시오."),
    "en": ("This report records whether each reference **could be confirmed** in public bibliographic databases and publisher records. "
           "F means 'not confirmed within the fixed search procedure, or the identifier points to a different work'; it is not a finding about the author's intent or about misconduct. "
           "Re-check F and B items against the original before relying on them."),
}


def md_escape(s: str) -> str:
    return (s or "").replace("|", "\\|").replace("\n", " ")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work")
    ap.add_argument("--out", required=True)
    ap.add_argument("--json")
    ap.add_argument("--lang", choices=["ko", "en"], default="ko")
    a = ap.parse_args()
    data = load_json(a.work)
    items = sorted(data["items"], key=lambda x: x["no"])
    L = LABEL[a.lang]
    grades = [((it.get("grade") or {}).get("grade")) for it in items]
    cnt = {g: grades.count(g) for g in GRADES}
    ungraded = [it["no"] for it in items if not it.get("grade")]
    verdict = paper_verdict(grades)
    total_searches = sum(len(it.get("searches", [])) for it in items)

    ko = a.lang == "ko"
    lines = []
    lines.append(f"# {'참고문헌 실재 확인 결과' if ko else 'Reference existence check'}: {data.get('source', '')}")
    lines.append("")
    lines.append(f"- {'생성' if ko else 'generated'}: {now_iso()}  ·  paper-refcheck")
    lines.append(f"- {'참고문헌 수' if ko else 'references'}: {len(items)}  ·  {'조회 횟수 합계' if ko else 'total searches'}: {total_searches}")
    lines.append(f"- {'등급 집계' if ko else 'grades'}: C {cnt['C']} · B {cnt['B']} · F {cnt['F']} · U {cnt['U']}" + (f" · {'미판정' if ko else 'ungraded'} {len(ungraded)}" if ungraded else ""))
    lines.append(f"- **{'논문 판정' if ko else 'paper verdict'}: {verdict}**")
    if ungraded:
        lines.append(f"- {'미판정 항목' if ko else 'ungraded items'}: {', '.join(map(str, ungraded))} ({'다음 세션에서 이어서 판정' if ko else 'resume in a later session'})")
    lines.append("")
    lines.append("> " + DISCLAIMER[a.lang])
    lines.append("")
    lines.append(f"## {'항목별 결과' if ko else 'Per-reference results'}")
    lines.append("")
    hdr = ["#", "등급" if ko else "grade", "오류 영역" if ko else "areas", "링크" if ko else "link", "조회" if ko else "searches", "참고문헌(인용 원문)" if ko else "reference (as cited)", "근거" if ko else "basis"]
    lines.append("| " + " | ".join(hdr) + " |")
    lines.append("|" + "---|" * len(hdr))
    for it in items:
        g = it.get("grade") or {}
        gl = L.get(g.get("grade") or "none")
        areas = ", ".join(g.get("areas") or []) or "-"
        link = g.get("link_status") or ("none" if not (it.get("doi") or it.get("url")) else "?")
        basis = g.get("reason") or ""
        if g.get("f_basis"):
            basis = f"[{g['f_basis']}] " + basis
        if g.get("u_basis"):
            basis = f"[{g['u_basis']}] " + basis
        if g.get("matched"):
            basis += f" ‖ {'실제 기록' if ko else 'record'}: {g['matched']}"
        lines.append(f"| {it['no']} | {gl} | {areas} | {link} | {len(it.get('searches', []))} | {md_escape(it['text'])} | {md_escape(basis)} |")
    lines.append("")
    fb = [it for it in items if (it.get("grade") or {}).get("grade") in ("F", "B")]
    if fb:
        lines.append(f"## {'F·B 항목 상세' if ko else 'F and B items in detail'}")
        lines.append("")
        for it in fb:
            g = it["grade"]
            lines.append(f"### #{it['no']} {g['grade']} — {md_escape(it['text'])}")
            lines.append(f"- {'영역' if ko else 'areas'}: {', '.join(g.get('areas') or []) or '-'}; {'근거 유형' if ko else 'basis'}: {g.get('f_basis') or '-'}; link: {g.get('link_status')}")
            if g.get("matched"):
                lines.append(f"- {'실제 기록' if ko else 'record found'}: {g['matched']}")
            lines.append(f"- {'판단' if ko else 'reason'}: {g.get('reason')}")
            for s in it.get("searches", []):
                lines.append(f"  - {s['system']} | {s['query'][:120]} | {s['result']}" + (f" | {s['note'][:120]}" if s.get("note") else ""))
            lines.append("")
    lines.append(f"## {'판정 기준' if ko else 'Grading rules'}")
    lines.append("")
    lines.append("- C: 실재가 확인되고 차이가 없거나 오타·표기·판본 차이로 설명됨" if ko else "- C: the work exists; differences are nil or explained by typos, notation or edition")
    lines.append("- B: 실재가 확인되지만 주요 서지 영역 한 곳에 중대한 오류" if ko else "- B: the work exists but one major bibliographic area has a significant error")
    lines.append("- F: 적절한 조회 후에도 확인되지 않음 / DOI·URL이 다른 문헌을 가리킴 / 두 영역 이상 중대한 오류 / 정체성을 바꾸는 교체" if ko else "- F: not found after a proper search / DOI or URL points to another work / significant errors in two or more areas / an identity-changing replacement")
    lines.append("- U: 15회 조회 후에도 판단 불가, 후보 없음, 비학술 자료, 접근 제한" if ko else "- U: undecidable after 15 searches, no candidate, non-scholarly material, or access limits")
    lines.append("- 논문 판정: F 1건 이상 또는 B 3건 이상 → 의심 검토 대상; 그 외 U 1건 이상 → 판단 보류; 그 외 → 의심 기준 미해당" if ko else "- Paper verdict: F ≥ 1 or B ≥ 3 → suspect, needs review; else U ≥ 1 → judgment withheld; else → does not meet the suspicion criteria")
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    summary = {"source": data.get("source"), "generated_at": now_iso(), "n_items": len(items), "grades": cnt, "ungraded": ungraded,
               "verdict": verdict, "total_searches": total_searches,
               "items": [{"no": it["no"], "grade": (it.get("grade") or {}).get("grade"), "areas": (it.get("grade") or {}).get("areas"),
                          "link_status": (it.get("grade") or {}).get("link_status"), "searches": len(it.get("searches", []))} for it in items]}
    if a.json:
        save_json(a.json, summary)
    print(f"report -> {a.out}" + (f"\nsummary -> {a.json}" if a.json else ""))
    print(f"C {cnt['C']} · B {cnt['B']} · F {cnt['F']} · U {cnt['U']} · ungraded {len(ungraded)} → {verdict}")


if __name__ == "__main__":
    main()
