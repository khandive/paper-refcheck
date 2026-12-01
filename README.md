# 논문 참고문헌 실재 확인(hallucination check) 스킬

**경향신문 <유령문헌의 습격> 기획**

논문 한 편의 참고문헌을 **전부** 뽑아, 인용된 문헌이 실제로 존재하는지 공개 서지 데이터베이스와 발행기관 자료로 확인하고, 항목마다 C/B/F/U 등급을 매긴 뒤 논문 단위 판정과 보고서를 만듭니다.

*A Claude Code
skill that extracts every reference of a paper, confirms each cited work exists (DOI → Crossref/OpenAlex → KCI·RISS·국회도서관·국립중앙도서관·PubMed·CNKI → publisher/repository → web search), grades each C/B/F/U within a 15-search cap, and writes a paper-level verdict and Markdown report.*

## 설치 / Install

Claude Code 세션 안에서:

```
/plugin marketplace add khandive/paper-refcheck
/plugin install paper-refcheck@paper-refcheck
```

플러그인 없이 쓰려면 `skills/paper-refcheck` 폴더를 `~/.claude/skills/paper-refcheck/`(개인) 또는 프로젝트의 `.claude/skills/paper-refcheck/`에 복사합니다.

**요구 사항 / Requirements**

- Claude Code **와 별도로 Python 3.11 이상이 설치되어 있어야 합니다.** Claude Code에는 파이썬이 포함되어 있지 않습니다. macOS·Linux는 대개 `python3`가 이미 있고, Windows는 [python.org](https://www.python.org/downloads/)에서 설치하면서 "Add python.exe to PATH"를 체크하거나 `winget install Python.Python.3.12`로 설치합니다. 스킬은 시작할 때 버전을 확인하고 없으면 설치 방법을 안내한 뒤 멈춥니다.
- 스크립트는 표준 라이브러리만 씁니다. PDF 입력에만 `pip install pypdf`(또는 pymupdf / pdfminer.six)가 필요합니다.
- 외부 API 키는 필요 없습니다. Crossref·OpenAlex는 공개 API를 그대로 씁니다.

## 사용 / Usage

Claude Code에서 다음처럼 말하면 스킬이 실행됩니다.

- `https://... 이 논문의 참고문헌을 검증해줘`
- `이 PDF의 참고문헌 전부 실재 확인해줘`
- `Check whether all references in this paper exist`
- 참고문헌 목록 텍스트를 붙여 넣고 `참고문헌 환각 검증`

진행 순서:

1. **추출** `extract_refs.py` — HTML·PDF·텍스트에서 모든 참고문헌을 `refs.json`으로 뽑습니다. 합쳐지거나 쪼개진 항목은 이 단계에서 바로잡습니다.
2. **자동 1차** `resolve_refs.py` — DOI 해석, Crossref·OpenAlex 일괄 조회, 6영역(제목·저자·자료유형·출처·연도·권호쪽수) 자동 대조. 
3. **판정** `grade.py` — 미해결 항목만 Claude가 검색 순서(식별자 → 학술 DB → 발행기관 → 웹)대로 확인합니다. 항목당 누적 15회 조회 상한, WebSearch는 항목당 2회. 중국어 문헌은 CNKI 1회 조회 루틴을 먼저 거칩니다. 모든 조회와 판정 근거가 `work.json`에 기록됩니다.
4. **보고서** `report.py` — `report.md`(항목별 표, F·B 상세, 기준)와 `summary.json`. 판정은 스크립트가 계산합니다.

작업 중단 뒤에도 같은 `work.json`으로 이어서 할 수 있습니다(긴 논문은 여러 세션에 나누어 진행).

## 판정 기준 / Grades

| 등급 | 의미 |
|---|---|
| **C** | 실재가 확인되고 차이가 없거나 오타·표기·판본 차이로 설명됨 |
| **B** | 실재가 확인되지만 주요 서지 영역 **한 곳**에 중대한 오류(경미한 차이는 C) |
| **F** | 적절한 조회 후에도 확인되지 않음 / DOI·URL이 **다른 문헌**을 가리킴 / **두 영역 이상** 중대한 오류 / **한 영역**의 정체성이 바뀌는 심각한 오류(저자 전원 교체 등) |
| **U** | 웹 15회 조회 후에도 판단 불가, 후보 없음, 비학술 자료, 접근 제한 |

논문 판정: F 1건 이상 또는 B 3건 이상 → **의심 검토 대상**, 그 외 U 1건 이상 → **판단 보류**, 그 외 → **의심 기준 미해당**.

전체 기준은 [`skills/paper-refcheck/references/grading-rules.md`](skills/paper-refcheck/references/grading-rules.md), 검색 순서는 [`search-playbook.md`](skills/paper-refcheck/references/search-playbook.md)에 있습니다.

## 결과 해석에 관한 고지 / Important

이 도구는 참고문헌 항목이 **공개 기록에서 확인되는지**를 기록합니다. F는 "정해진 조회 절차 안에서 확인되지 않았거나 식별자가 다른 문헌을 가리킨다"는 뜻이며, 저자의 의도나 연구 부정에 대한 판단이 아닙니다. 접근이 제한된 자료, 오래된 회색문헌, 비영어·비한국어 문헌은 실재하더라도 U나 F로 남을 수 있습니다. F·B 항목은 원문과 대조해 재확인한 뒤 활용하십시오.

The tool never solves CAPTCHAs, never logs in, and never works around access blocks; sites that block automated access are recorded as `blocked` and the item is graded on what remains.

## 네트워크 접근과 데이터 처리 / Network access and data handling

이 플러그인의 스크립트가 외부로 보내는 것은 **참고문헌 항목의 서지 텍스트**(저자·제목·학술지·연도 등)와 DOI뿐입니다. 논문 본문, 사용자 정보, 작업 폴더의 다른 파일은 보내지 않으며, 어떤 결과도 외부에 저장하지 않습니다. 모든 결과는 로컬 작업 폴더의 `refs.json`·`work.json`·`report.md`에만 기록됩니다.

| 접근 대상 | 스크립트 | 보내는 것 | 목적 |
|---|---|---|---|
| `api.crossref.org`, `doi.org` | resolve_refs.py | DOI, 서지 텍스트 | DOI 해석, 서지 후보 조회 |
| `api.openalex.org` | resolve_refs.py | 서지 텍스트 | 서지 후보 조회 |
| `kns.cnki.net`, `oversea.cnki.net` | cnki_search.py | 제목·저자 검색어 | 중국어 문헌 1회 조회 (CAPTCHA가 나오면 중단) |
| Claude의 WebSearch / WebFetch 도구 | SKILL.md 지시에 따라 Claude가 호출 | 검색어, 공개 기록 페이지 URL | 학술 DB·발행기관·웹 검색 |

선택 사항으로 `resolve_refs.py`에 `--mailto` 옵션으로 연락용 이메일을 직접 지정하면 그 이메일이 Crossref·OpenAlex 요청에 `mailto` 매개변수로 함께 전송됩니다. 환경변수나 설정 파일은 읽지 않습니다. 두 서비스는 연락처를 밝힌 프로그램을 더 안정적인 서버(polite pool)로 보내 주며, 그 이메일은 서버에 과부하가 생겼을 때 연락하는 용도로만 씁니다. 설정하지 않으면 아무것도 보내지 않고 익명으로 조회하며 기능은 같습니다. 스크립트는 로그인·쿠키·CAPTCHA 우회를 하지 않으며, 접근이 막힌 사이트는 `blocked`로 기록하고 넘어갑니다.

*The scripts send only the bibliographic text of each reference (and its DOI) to Crossref, doi.org, OpenAlex and, for Chinese-script items, one CNKI search page. Nothing else leaves the machine, nothing is stored remotely, and results are written only to the local working folder. No credentials are used or requested.*

## 폴더 구조 / Layout

```
.claude-plugin/plugin.json, marketplace.json
skills/paper-refcheck/SKILL.md            # 절차 (Claude가 읽는 지시문)
skills/paper-refcheck/references/         # 판정 기준, 검색 순서
skills/paper-refcheck/scripts/            # extract_refs.py, resolve_refs.py, grade.py, cnki_search.py, report.py
agents/ref-verifier.md                    # 항목이 많을 때 병렬로 쓰는 검증자 에이전트
```

## 배경 / Background

2025~26년 한국연구재단 KCI 학술지 논문 2000편과 전국 221개 대학 학위논문 1000편을 검증한 아래 기사의 작업에서 정리된 절차와 판정 규칙을 공개 도구로 옮긴 것입니다.

[배경 기사]

우수 학술지 논문 10편 중 1편꼴로 ‘AI 표절’ 의심

https://www.khan.co.kr/article/202611260700021

“너도 AI 썼지” 불신 팽배…AI 부정활용에 골머리 앓는 학회들

https://www.khan.co.kr/article/202611260700011

## License

MIT
