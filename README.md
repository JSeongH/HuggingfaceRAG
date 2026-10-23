# 🤗 오픈소스 AI 모델 검색기 (huggingfaceRAG)

Hugging Face **모델 카드**를 근거로 모델의 라이선스·지원 언어·용도·차이를 답하는 RAG 서비스입니다.
모든 답변에 근거(출처)를 붙이고, 근거가 없으면 답하지 않습니다. 저장된 문서에 없는 모델은 Hugging Face에서 찾아 저장한 뒤 답하고, 다음 질문부터는 내부 문서와 답변 캐시로 빠르게 답합니다.

- 도메인: Hugging Face 모델 (처음 `openai` 조직 37개 → 질문으로 외부 수집해 현재 **96개 모델 · 근거 조각 1,734개**)
- 답변 모델: OpenAI 호환 API `gpt-4.1`, 임베딩 `text-embedding-3-large`, 벡터 DB: ChromaDB
- 진행 기록: [`docs/PROGRESS.md`](docs/PROGRESS.md)(단계·결정·근거) · [`docs/REVIEW_LOG.md`](docs/REVIEW_LOG.md)(Claude↔Codex 검토 기록)

---

## 1. 실행 방법

```bash
uv sync                                        # 의존성 설치 (uv만 사용)
cp .env.example .env                           # LLM_API_KEY=... 를 채운다 (키 값은 저장소에 넣지 않음)
uv run python scripts/check_setup.py           # 설정·채팅·임베딩 연결 확인

# 데이터 준비 (처음 한 번)
uv run python scripts/collect.py               # HF_ORG(openai) 모델 카드 수집 → data/raw/*.json
uv run python scripts/index_raw.py             # 조각으로 나눠 임베딩 → data/vectordb (model_documents + model_metadata)
uv run python scripts/index_metadata.py        # (8-6 이전 자료만) raw로 항목 메타데이터 컬렉션 채우기, HF 호출 없음
uv run python scripts/refresh_models.py        # 바뀐 모델만 다시 받기 (HF sha 비교)
uv run python scripts/check_metadata.py        # 저장 자료가 schema.py 정의와 맞는지 확인 (읽기 전용)

uv run streamlit run app/streamlit_app.py      # 화면 실행
```

`data/`는 git에 올리지 않습니다(원본·벡터 DB는 위 스크립트로 다시 만들 수 있음).
`collect.py`는 `HF_ORG`(openai) 모델 37개만 받습니다. 지금의 96개 중 나머지 59개(meta-llama·Qwen·mistralai 등)는 **질문할 때 외부 수집으로** 저장된 것이라, 같은 상태를 만들려면 그 모델들에 대해 질문하거나(예: "Llama 3의 라이선스는?") 화면에서 질문해 수집해야 합니다.

## 2. 동작 흐름 (RAG 파이프라인)

```
질문 ─▶ [retrieve 노드] ───────────────────────────────▶ (캐시 적중·거절이면 바로 끝)
          ① 화면에서 고른 모델이면 그 모델의 요약 조각 확인 (없으면 거절)
          ② 질문에서 모델 이름 추출 (프롬프트: KEYWORD_PROMPT)
          ③ 답변 캐시 확인 (모델 집합이 같고 질문이 비슷하면 바로 답)
          ④ 처음 보는 모델 → Hugging Face Hub에서 후보 찾기 → 카드 수집·저장
          ⑤ 이름이 맞는 모델 범위에서 근거 검색 (+ 고른 모델의 요약 조각은 항상 포함)
       ─▶ [generate 노드]
          ⑥ 근거 번호를 붙인 문서로 답변 생성 (프롬프트: SYSTEM_PROMPT)
          ⑦ 근거 검증: 인용 번호·숫자가 출처에 있는지 확인, 못 하면 그 문장을 뺌
          ⑧ 실제로 인용한 출처만 표시 → 답변 캐시에 저장
```

**두 모델 비교표 (도메인 특화 기능):** 같은 그래프를 비교 경로로 실행합니다(`compare_models(a, b)`).
- retrieve: 두 모델의 요약 조각 확인(하나라도 없으면 거절) → 비교 캐시 확인 → 모델마다 따로 요약 1 + 검색 `TOP_K-1`개 (한쪽으로 근거가 쏠리지 않게)
- generate: `COMPARE_PROMPT`로 표(라이선스·작업 종류·라이브러리·기반 모델·지원 언어·크기) + 한두 문장 요약 → **칸 단위 근거 검증**: 칸마다 인용 번호·숫자가 출처에 있고 인용한 조각이 그 열의 모델 것인지 확인, 못 하면 "확인되지 않음". 머리행이 `| 항목 | A | B |`(이름순)와 다르면 어느 열이 어느 모델인지 확신할 수 없어 거절
- 왜 비교표인가: 모델을 고르는 실제 결정은 "A와 B 중 무엇을 쓸까"이고 기준이 정해진 항목이라 표가 맞습니다. 대부분 카드 메타데이터라 근거로 확인하기 쉽습니다
- 캐시는 질의응답과 따로(`mode=compare`), 모델 쌍은 이름순으로 정렬해 (A, B)와 (B, A)가 같은 결과

LangGraph 구조 확인: `uv run python scripts/show_graph.py` (노드: `retrieve`, `generate`)

| 단계 | 파일 |
|---|---|
| 수집 | `src/huggingfacerag/ingest/loaders.py`(카드 받기·raw 저장), `collector.py`(외부 수집), `refresh.py`(sha 변경 감지) |
| 색인 | `ingest/chunker.py`(본문 조각 + 요약 조각), `ingest/indexer.py`, `store/vectordb.py` |
| 검색 | `search/retriever.py`(거리 필터·중복 제거), `search/external.py`(모델 이름 추출·Hub 검색·이름 비교) |
| 생성 | `rag/generator.py`(LangGraph 두 노드·프롬프트·출처), `rag/verify.py`(근거 검증), `rag/cache.py`(답변 캐시) |
| 정의 | `schema.py`(저장 자료 메타데이터), `config.py`(모든 설정값) |
| UI | `app/streamlit_app.py`, `.streamlit/config.toml` |

## 3. 저장 자료와 메타데이터 (요구사항 3)

자세한 정의는 [`src/huggingfacerag/schema.py`](src/huggingfacerag/schema.py).

| 저장 위치 | 자료 | 주요 필드 |
|---|---|---|
| `data/raw/*.json` | 모델 카드 1개 (`ModelDocument`) | `model_id` · `title` · `source_url` · `source_type` · `fetched_at` · `sha` · `card_data` · `text` |
| 컬렉션 `model_documents` | 근거 조각 (`ChunkMetadata`) | 위 필드(본문·YAML 제외) + `chunk_index` · `chunk_type`(`summary`=모델 메타데이터 요약 / `body`=카드 본문) |
| 컬렉션 `model_metadata` | 항목 메타데이터, 모델 1개 = 문서 1개 (`ModelMetadata`) | 출처 필드 + 필터 필드 `license` · `pipeline_tag` · `library_name` · `languages` · `base_model`(값 목록을 소문자로 정규화해 `\|`로 이음). 텍스트 = 요약 문장 + 언어 코드 |
| 컬렉션 `answer_cache` | 답변 캐시 (`CacheMetadata`) | `model_key` · `mode`(qa/compare) · `source_models` · `answer` · `sources` · `created_at` |

- 조각 id: `{model_id}::{순번}`, 요약 조각은 `{model_id}::summary` → 다시 색인해도 덮어쓰기만 일어남
- 모델 메타데이터 1건의 색인 텍스트(요약 조각): `card_data`의 license·pipeline_tag·library_name·base_model·datasets·tags·지원 언어 수를 영어+한국어 문장으로

## 4. 주요 설정값 (`config.py`, 모두 실험 근거를 주석과 PROGRESS.md에 기록)

| 설정 | 값 | 근거 요약 |
|---|---|---|
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | 1000 / 100 | whisper 카드 실험: 300 → 맥락 부족, 3000 → 주제 섞임 |
| `TOP_K` / `RETRIEVE_CANDIDATES` | 5 / 15 | 정답 조각이 3등 안. 양자화판의 같은 본문이 자리를 채워 넉넉히 가져와 중복 제거 |
| `MAX_DISTANCE` | 0.50 | 전체 검색 12문항: 답 있음 ≤0.565 / 답 없음 ≥0.597 |
| `SCOPED_MAX_DISTANCE` | 0.65 | 모델로 범위를 좁힌 검색에선 거리로 답 유무를 못 가름 → 답변 단계(검증)에 맡김 |
| `CACHE_THRESHOLD` | 0.25 | 모델 집합이 같은 쌍: 맞혀야 함 ≤0.188 / 놓쳐야 함 0.356 |
| `CACHE_MAX_AGE_DAYS` | 7 | 사용자 결정(정책 값) |
| `EXTERNAL_SEARCH_LIMIT` / `EXTERNAL_FAMILY_LIMIT` | 3 / 20 | 4~5등은 파생 모델. 공식 조직 계열 20개 안에 맞는 모델이 모두 들어옴 |

## 5. 데이터 출처와 이용 조건

- **출처:** Hugging Face Hub의 공개 모델 저장소 README(모델 카드)와 카드 YAML(`card_data`). `huggingface_hub`의 `HfApi`·`hf_hub_download`로 받고, 각 답변에는 원문 링크(`https://huggingface.co/{model_id}`)를 붙입니다.
- **모델 라이선스 표기:** 저장된 96개 모델 카드의 `card_data.license`: apache-2.0 44 · mit 15 · llama3.2 12 · llama3.1 8 · llama3 4 · llama2 4 · llama3.3 1 · other 3 · 표기 없음 5. 이것은 **모델(가중치·코드)에 대한 라이선스 표기**이며, Llama 계열은 Meta의 커뮤니티 라이선스(별도 이용 정책)가 적용됩니다.
- **카드 문서의 이용 조건:** 모델 카드(README) 문서 자체의 이용 조건은 모델별로 따로 확인하지 않았습니다. 이 서비스는 카드 내용을 근거로 짧게 인용·요약하고 원문 링크를 붙일 뿐 문서를 재배포하지 않으며, 모델 가중치도 받거나 배포하지 않습니다. `other` 3건과 표기 없음 5건은 **이용 조건 미확인**입니다.
- 수집 대상은 공개(또는 카드가 공개된 gated) 저장소만이며, 인증 토큰 없이 공개 API로 받습니다.
- 위험 도메인 여부: 의료·금융 같은 조언 도메인이 아니므로 면책 문구는 두지 않습니다. 다만 라이선스 답변은 카드 표기를 옮긴 것이므로 실제 사용 전에는 원문 라이선스를 확인해야 합니다.

## 6. 화면 기능

- 사이드바 **질문할 모델** 선택: 모델을 고르면 질문에 모델 이름이 없어도 그 모델 카드로 답하고, 대화 기록이 모델별로 따로 남습니다("🔍 전체에서 찾기"는 질문 속 모델 이름으로 찾음)
- 모드 전환 **💬 질의응답 / 🆚 모델 비교 / 🔎 조건으로 찾기**: 비교 모드에서 모델 A·B를 고르고 "비교하기" → 비교표·출처·라이선스 원문 확인 안내 (같은 모델 둘이면 버튼 비활성, 채팅 입력 없음)
- 조건으로 찾기: 조건 입력(또는 예시) → "이렇게 이해했어요"(해석) → 모델 카드(이유·출처) → **💬 이 모델에 질문하기**로 그 모델 대화. 결과가 `EXPLORE_CANDIDATES`(20)개를 넘으면 조건을 좁혀 달라고 안내, 확인할 수 없는 조건·없음·확인 실패를 구분해 안내
- 예시 질문 버튼, 지식 현황(모델·캐시·근거 조각 수), 사용 모델 표시, 지금 대화만 지우기
- 답변마다 **📚 출처** 상자(인용 번호·제목·링크·출처 유형), 배지: ⚡ 이전 답변 재사용 · 🔎 외부 수집·저장 · 🔍 근거 미확인 문장·칸 제외 · ⏱ 응답 시간

## 7. 검증 스크립트

| 스크립트 | 확인 내용 | 최근 결과 |
|---|---|---|
| `scripts/graph_check.py` | LangGraph 노드 실행 순서(정상·캐시·거절·옛 캐시), 출처 유형 | 6/6 |
| `scripts/ui_check.py` | 화면 동작(예시 1회 소비, 오류 시 기록 없음, 모델별 대화, 출처 유형, 키 누락·초기화 실패·색인 0건 안내, 진행 상태 4경로, 비교 모드, 조건 탐색 모드) | 28/28 |
| `scripts/explore_check.py` | 조건 탐색: 판정·해석·선별·상태 규칙 14개(가짜 LLM), 메타데이터 저장 실패 → 재수집 복구, refresh 메타데이터 sha 조건, 실제 탐색 14개(정답 있는 10개 정밀도·재현율 100%, 상한 초과·없음·확인 불가), 해석 누락·반전 주입 5개 | 37/37 (2회 연속) |
| `scripts/compare_check.py` | 비교표: 표·문장 검증 규칙 19개(칸 검사·머리행·단독 표 줄·인용 빌려 쓰기 등) + 실제 비교 3쌍(정해진 6행·칸 근거·두 모델 출처), 역순 쌍 캐시, 요약 없으면 거절, 캐시 모드 분리 | 27/27 (2회 연속) |
| `scripts/selected_model_check.py` | 모델 선택 답변(캐시 분리, 요약 없으면 거절, 검색 0개 + 요약) | 4/4 |
| `scripts/refresh_experiment.py` | 재수집 실패 주입(잔여 조각·raw 손상·삭제 실패 등) | 10/10 |
| `scripts/check_metadata.py` | 저장 자료가 메타데이터 정의와 맞는지, raw↔조각 sha 일치 | 문제 0 · sha 96/96 |
| `scripts/verify_experiment.py` | 근거 검증 오탐 (정답 5문항) | 실행마다 0~2 — LLM 답 문구에 따라 달라짐. 최근: "총 5 million"(출처의 1 million + 4 million을 모델이 더함 — 계산한 숫자는 통과시키지 않음), "117B(1170억)"(프롬프트 규칙 5 위반이라 잡는 게 맞음) |
| `scripts/search_experiment.py` · `scoped_distance_experiment.py` · `cache_experiment.py` | 기준값 실험 (`MAX_DISTANCE`·`SCOPED_MAX_DISTANCE`·`CACHE_THRESHOLD`) | PROGRESS.md 결정 기록 |

## 8. 알려진 한계

- 한국어 질문이 영어 카드의 표·문장을 못 찾아 거절하는 경우가 있음 (예: Llama 3.1 컨텍스트 길이 `128k`, Qwen2.5-7B 토큰 수). 틀린 답 대신 거절하는 쪽의 실패
- 개수·목록 질문("MIT 라이선스 모델은 몇 개?")은 벡터 검색으로 답할 수 없음 (집계 기능 없음)
- 질의응답 화면의 비교 질문은 TOP_K 5개를 두 모델이 나눠 써 한쪽 근거가 적을 수 있음 → 🆚 모델 비교 모드를 쓰면 모델마다 따로 모음
- 요약 조각이 지원 언어를 "N개 언어"로만 적어(card_data의 language 개수) 비교표에도 개수만 나옴 (예: Qwen2.5-7B는 카드 메타데이터에 `en`만 있어 "1개 언어"). 언어 코드까지 적으려면 요약 조각 형식을 바꾸고 재색인해야 함
- 근거 검증은 규칙 검사라, 모델이 출처 숫자로 계산한 값(합계 등)은 맞더라도 "출처에 없는 숫자"로 보고 그 문장을 뺀다
- 두 컬렉션(항목 메타데이터·모델 카드)의 검색 결과를 하나로 병합하지 않고, 외부 수집 후보를 LLM으로 선별하는 단계가 없음
- 조건 탐색은 메타데이터 필드(라이선스·작업 종류·라이브러리·지원 언어·기반 모델)로 확인할 수 있는 조건만 찾는다. "가벼운", "성능 좋은"은 안내만 함. 해석 확인도 LLM이라 조건 누락을 줄이지만 보장하지는 않음(그래서 해석을 화면에 항상 보여 줌)
