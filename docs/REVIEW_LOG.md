# 검토 기록 (Claude ↔ Codex 협업 모드)

AGENTS.md "협업 모드" 절차의 기록. 단계마다 회차별로 남긴다.
결정된 값·배운 것은 `PROGRESS.md`, 검토 과정(누가 무엇을 지적했고 어떻게 반영했는지)은 여기에 쓴다.

형식:
- **회차 N — 초안 검토 / diff 검토** · 판정: APPROVE | REQUEST_CHANGES
  - 지적: …
  - 반영: …(반영함 / 반영 안 함 + 이유)
- 실험 결과, 커밋 해시, 사용자에게 넘긴 사항

---

## 6-2. 만료 처리 (sha 변경 감지 + 캐시 정리)

- 사용자 결정(정책 값): `CACHE_MAX_AGE_DAYS = 7` (2026-10-23, 선택지 중 추천안)

### 회차 1 — 초안 검토 · 판정: REQUEST_CHANGES (Codex, 2026-10-23)
| # | 심각도 | 지적 | 반영 계획 (Claude) |
|---|---|---|---|
| 1 | 상 | delete → upsert 중 upsert 실패 시 기존 청크가 사라짐 (raw만 새 버전) | 순서 변경: 새 청크 upsert → 새 id에 없는 옛 청크만 삭제 → 성공 후 save_raw. 실패 시 옛 데이터 보존 |
| 2 | 상 | 전체 검색 캐시(model_key="")는 갱신된 문서를 인용해도 지워지지 않음 | 캐시에 인용한 모델 목록(`source_models`)을 함께 저장, 무효화 시 model_key 또는 source_models로 판단 |
| 3 | 상 | invalidate 실패 후엔 sha가 같아져 재시도 불가 | 순서 변경: 캐시 무효화를 문서 저장 **전**에 실행 (캐시 삭제는 항상 안전). 문서 저장이 실패하면 sha가 그대로라 다음 실행에서 재시도 |
| 4 | 중 | 카드 본문과 sha가 다른 버전일 수 있음 | 확인 결과 `ModelCard.load()`에 revision 인자 없음 → `hf_hub_download(repo, "README.md", revision=sha)`로 받은 파일을 `ModelCard.load(path)`로 읽어 sha 고정 |
| 5 | 중 | 기존 데이터 이행 계획 부족 (6-1 이전 캐시) | 6-1 이전 캐시는 커밋 4917289 직후 사용자 요청으로 이미 비움(7→0). sha 없는 문서는 "변경됨"으로 보고 재수집 — 전체 재수집은 사용자 확인 후 |
| 6 | 중 | 7일이 승인되지 않은 정책값 / created_at 형식 오류 시 예외 | 7일은 사용자가 AskUserQuestion으로 결정(위 기록) — Codex에 근거 전달 누락이었음. created_at 파싱 실패는 만료로 처리 |
| 7 | 중 | 실험이 정상 경로뿐 | 임시 Chroma 경로에서 실험: 청크 수 감소, sha 없는 문서, 전체 검색 캐시 무효화, 만료 경계, upsert·invalidate 실패 주입 |

- 상태: 반영 계획 작성까지 완료, 코드 미수정. 다음: 수정 초안으로 회차 2 검토

### 회차 2 — 초안 v2 검토 · 판정: REQUEST_CHANGES (Codex)
회차 1 해결 여부: 1 미해결 · 2 미해결 · 3 해결 · 4 해결 · 5 미해결 · 6 해결 · 7 해결(실제 통과는 diff 검토 때 확인)

| # | 심각도 | 지적 | 반영 계획 (Claude) |
|---|---|---|---|
| 1 | 상 | `save_raw()`가 인덱싱보다 먼저 → upsert 실패 시 raw만 새 버전 | 순서: 캐시 삭제 → 카드 받기 → index → **save_raw는 마지막** |
| 2·5 | 상 | `source_models` 없는 기존 캐시는 무효화에서 누락 | 현재 캐시 0개 확인(Claude 실행). 그래도 `source_models` 없는 캐시는 무효화 때 보수적으로 삭제 |
| 새 | 상 | upsert 후 잔여 조각 삭제가 실패하면 summary sha가 이미 새 값 → 다음 실행에서 unchanged로 건너뛰어 옛 조각이 영구히 남음 | "갱신 완료"를 3조건으로: ① 그 모델 모든 조각의 sha가 현재 sha ② 요약 조각 존재 ③ raw 원본 sha도 같음. 어디서 실패해도 불일치가 남아 재시도 |
| 권고 | 하 | 만료 경계 실험의 시각이 흔들림 | `is_expired(meta, now=None)`로 시각 주입, 정확히 7일 경계 검증 |

- Claude 의견: 지적 모두 동의 (의견 충돌 아님 → 사용자 확인 불필요)

### 회차 3 — 초안 v3 검토 · 판정: REQUEST_CHANGES (Codex)
회차 2 해결 여부: 1 해결 · 2·5 해결 · 새 상 해결 · 하 권고 해결

| # | 심각도 | 지적 | 반영 (v4) |
|---|---|---|---|
| 새 | 중 | `save_raw()`가 쓰다 실패하면 깨진 JSON이 남고, 다음 실행은 `raw_sha()` 파싱 실패로 매번 중단 → 복구 불가 | ① 원자적 쓰기: 임시 파일에 다 쓴 뒤 `os.replace` ② `raw_sha()`가 파일 없음·깨진 JSON이면 None → 갱신 필요로 처리. 실험 9(깨진 JSON 복구)·10(replace 실패 시 기존 파일 유지) 추가 |

### 회차 4 — 초안 v4 검토 · 판정: APPROVE (Codex)
- 회차 3 지적 해결: 임시 파일에 쓴 뒤 `os.replace` → 쓰기·교체 실패 시 기존 raw 보존 / 깨진 JSON은 `raw_sha()`가 None → 재수집
- 권고(하): 같은 모델을 동시에 저장하면 고정 임시 파일명이 충돌 → **반영함** (임시 파일명에 프로세스 번호)
- 참고: 1차 실행은 Claude가 건 10분 제한(`timeout 600`)에 걸려 종료(코드 143) → 검토 범위를 v4 변경분으로 좁혀 재실행

### 구현 + 실험 (Claude)
- 반영 파일: config.py(`CACHE_MAX_AGE_DAYS`), ingest/loaders.py(sha 고정 카드 받기, `raw_path`, 원자적 `save_raw`), ingest/indexer.py(upsert → 잔여 조각 삭제), rag/generator.py(출처에 `model_id`), rag/cache.py(`source_models`, `invalidate`, `is_expired`, 조회 시 만료 삭제), ingest/refresh.py(새), scripts/refresh_models.py(새), scripts/refresh_experiment.py(새)
- `scripts/refresh_experiment.py` (임시 DB·raw, HF 호출은 가짜, 임베딩만 실제): **10/10 PASS**
  1 조각 수 감소 5→2 · 2 upsert 실패 시 보존→재시도 · 3 sha 없는 문서 · 4 전체 검색·옛 형식 캐시 삭제(다른 모델 유지) · 5 만료 경계 5/5 · 6 invalidate 실패 · 7 잔여 조각 삭제 실패 · 8 save_raw 실패 · 9 깨진 JSON 복구 · 10 os.replace 실패 시 기존 raw 유지
- 실제 경로 확인: `fetch_model_card('openai/gpt-oss-20b')` sha 고정으로 본문 6,978자 / 실제 DB 조각 1,734·캐시 0 그대로 / sha 기록 없는 기존 모델은 `is_current=False`(첫 refresh 때 재수집 대상)

### 회차 5 — diff + 실험 결과 검토 · 판정: APPROVE (Codex)
- 승인 초안 v4의 갱신 순서·sha 고정·잔여 조각 삭제·raw 복구·캐시 무효화가 실제 코드에 반영됨
- collect_models·index_raw.py·answer()·Streamlit 출처 표시 호환성에 중대한 문제 없음 (정적 검토, 실험은 직접 재실행하지 않음)
- 7일 정책값의 사용자 결정 기록 확인
- 권고(하) 3개 → **후속 작업으로 남김** (승인된 diff를 바꾸지 않고 커밋한 뒤 별도로 반영·검토)
  1. 같은 프로세스 안 동시 저장까지 막으려면 PID 대신 `tempfile`로 고유 임시 파일
  2. 실험 10을 refresh의 failed 기록 → 다음 실행 복구까지 확장
  3. 실험의 HF URL·임베딩 차원 3072 하드코딩 → `config.HF_BASE_URL`·실제 임베딩 길이 사용
- 커밋: 이 기록과 같은 커밋 (`feat: HF sha로 바뀐 모델만 다시 받고…`). 규칙 변경(AGENTS.md 협업 모드)은 바로 앞 docs 커밋
- 사용자에게 넘긴 사항: **전체 재수집**(sha 기록 없는 기존 모델 약 110개, 모델당 약 3초) 실행 여부

---

## 6-4. 요구사항 3 메타데이터 정의 (`schema.py`)

- 배경: 필드가 loaders·chunker·cache에 흩어져 있고 `schema.py`는 1단계부터 0바이트. 요구사항 3을 "정의 + 코드가 실제로 사용 + 데이터와 일치 확인"으로 채운다
- 사용자 결정: 순서 ① 메타데이터 정의 → ② 전체 재수집(실행 확인) → ③ Streamlit 꾸미기 (2026-10-23)
- 현재 데이터(Claude 확인): raw 96개·조각 1,734개 모두 필수 필드 있음, sha 기록 0개(재수집 전), 캐시 0개

### 회차 1 — 초안 검토 · 판정: APPROVE (Codex)
- 필수 필드·용도·저장 위치가 정의되어 요구사항 3 충족, 출처·캐시 무효화 필드도 실제 코드와 일치, 동작하지 않는 설정 없음
- 권고(하) 3개 → **모두 반영함**
  1. `missing_fields()`는 키 존재만 검사 → docstring과 확인 스크립트에 검사 범위 명시
  2. raw는 Hub API 전체 응답이 아님, 1-5의 API 필드 보관·대체 규칙은 미구현 → `schema.py` 모듈 설명에 명시
  3. sha 기록률은 최신성 보장이 아님 → `check_metadata.py`가 raw ↔ 조각 sha 일치까지 확인
- 구현 후 승인 조건: 필드 누락 차단 실험 + 기존 흐름 회귀

### 구현 + 실험 (Claude)
- 반영: `schema.py`(ModelDocument·ChunkMetadata·CacheMetadata, `DOCUMENT_ONLY_FIELDS`, `missing_fields`, `check_document`), chunker(`DOCUMENT_ONLY_FIELDS` 사용, `EXCLUDED_FIELDS` 삭제), indexer(저장 직전 `check_document`), loaders·cache(타입 표기), `scripts/check_metadata.py`(새, 읽기 전용)
- `check_metadata.py` 실제 데이터: 원본 96 · 조각 1,734(모델 96) · 캐시 0 → **문제 0개**, sha 일치 0/96 (재수집 전, 예상대로)
- 필드 누락 차단(임시 DB): `source_url` 뺀 문서 → ValueError, **임베딩 호출 0회** ✅ / 정상 문서 10조각 저장, 메타데이터에 text·card_data 없음 ✅
- 회귀: `answer()` whisper 질문 → 99개 언어 [1], 반환 키 그대로 ✅

### 회차 2 — diff + 실험 검토 · 판정: REQUEST_CHANGES (Codex)
| 심각도 | 지적 | 반영 |
|---|---|---|
| 중 | `check_metadata.py`가 `get_collection()`(get_or_create)을 써서 DB·컬렉션이 없으면 만든다 → 읽기 전용 아님 | `PersistentClient` + `list_collections()`로 **있는 컬렉션만** 열기. DB 폴더·근거 컬렉션이 없으면 exit 1, 캐시 컬렉션이 없으면 0개로 보고(만들지 않음). 없는 경로로 실행 → exit 1, 폴더 생성 안 됨 확인 |
| 하 | chunker의 `ChunkMetadata` 타입 표기가 주석뿐 | 본문·요약 조각 메타데이터를 `ChunkMetadata`로 타입 표기 |
| 하 | REVIEW_LOG의 캐시 0개 ↔ 실험 결과 1개 불일치 | 측정 시점 구분: 0개는 구현 직후, 1개는 `answer()` 회귀 실험이 캐시 1건을 저장한 뒤 |
- 회귀 근거 추가: `scripts/refresh_experiment.py` 10/10 PASS(refresh·index 경로), 필드 누락 차단 2/2 PASS
- 참고(Claude 발견): 벡터 DB에 이 프로젝트 코드가 만들지 않은 컬렉션 `HF_AI_Model`이 있음 → 건드리지 않음, 사용자에게 보고

### 회차 3 — 수정분 검토 · 판정: REQUEST_CHANGES (Codex)
- 해결 확인: 컬렉션은 `get_collection`으로만 열어 생성 안 함, `ChunkMetadata` 실제 타입 표기, 캐시 측정 시점 구분
- [중] 폴더 존재만 확인 → **이미 있는 빈 폴더**에서는 `PersistentClient`가 DB를 만들 수 있음. `created? False`는 폴더가 없는 경우만 검증
- 반영: DB 파일(`chroma.sqlite3`) 존재까지 확인, 없으면 exit 1
- 실험: 없는 폴더·빈 폴더 모두 exit 1, 폴더 내용 전후 동일(빈 폴더 `[]` → `[]`)
  - Claude 실수 기록: 첫 빈 폴더 실험은 Git Bash `/tmp` 경로가 Python에 `\tmp\...`로 전달돼 실제로는 "없는 폴더"를 시험했음 → Python `tempfile`로 폴더를 만들어 다시 실험

### 회차 4 — 수정분 검토 · 판정: APPROVE (Codex)
- `PersistentClient` 생성 전에 `chroma.sqlite3` 존재 확인 → [중] 해결. 없는 폴더·빈 폴더 모두 exit 1, 전후 폴더 내용 동일 확인. 새 문제 없음
- 커밋: 이 기록과 같은 커밋 (`feat: 요구사항 3 메타데이터 정의…`)

---

## 전체 재수집 (6-2 후속, 사용자 확인 받아 실행)
- 1회차 `scripts/refresh_models.py`: 다시 저장 96 / 그대로 0 / 실패 0 / 지운 캐시 1 (4분 30초)
- 2회차: 다시 저장 0 / 그대로 96 / 실패 0 (25초)
- `scripts/check_metadata.py`: 원본 96 · 조각 1,734 · 캐시 0, sha 일치 96/96, 문제 0개
- 조각 수가 그대로인 이유: 6-2 이전 수집 이후 카드가 바뀐 모델이 없어 실제 잔여 조각은 없었음

---

## 7. Streamlit 화면 꾸미기 (사용자 요청)

### 회차 1 — 초안 검토 · 판정: REQUEST_CHANGES (Codex)
| 심각도 | 지적 | 반영 (v2) |
|---|---|---|
| 중 | `st.pills` 선택값을 제출처럼 사용 → 예외·대화 지우기 뒤 rerun에서 자동 재요청 | 예시 버튼 + on_click 콜백이 `pending_question`에 넣고 본문이 `pop`으로 한 번만 꺼냄. chat_input과 같은 경로 |
| 중 | `knowledge_stats()`가 예외 처리 밖 → 조회 실패 시 대화·입력창까지 안 그려짐 | `try/except`, 실패 시 사이드바 안내만 |
| 중 | `@st.cache_data(ttl=30)` 하드코딩 (설정값 위치 규칙) | 측정: 첫 호출 348ms, 이후 8ms → **캐시 자체를 없앰** (설정값 불필요) |
| 하 | TTL 때문에 통계가 늦게 바뀜 | 캐시 없음 + 사이드바를 답변 처리 뒤에 그림 |
- 추가 발견(Claude): 사이드바를 뒤에 그리면 오류 때 `st.stop()`이 사이드바까지 막음 → `return`으로 변경
- 테마 `.streamlit/config.toml`은 Codex가 Streamlit 표준 설정으로 타당하다고 확인

### 회차 2 — 초안 v2 검토 · 판정: APPROVE (Codex)
- 회차 1 지적 4개 모두 해결 확인. 콜백은 본문보다 먼저 실행되고, 최상위 `chat_input`은 하단 고정이라 실행 순서 문제 없음(Streamlit 공식 문서 근거)
- 권고(하): `or` 단락 평가로 직접 입력이 있으면 `pop()`이 생략돼 예시가 남음 → **반영함**: pending을 먼저 꺼내고 직접 입력 우선

### 구현 + 확인 (Claude)
- 반영: `app/streamlit_app.py`(초안 v2 + 권고), `.streamlit/config.toml`(테마), `scripts/ui_check.py`(새, AppTest)
- `scripts/ui_check.py` **6/6 PASS**: 첫 화면 · 예시 클릭 → 답변·출처 상자 · 예외 시 기록 없음·rerun 재요청 없음·사이드바 유지 · 직접 입력 우선·예시 폐기 · 대화 지우기 · 통계 실패 시 안내·채팅 계속
- 실제 `answer()` AppTest 1회: 정상 답변·출처, 사이드바 캐시 수가 같은 실행에서 갱신
- 실제 화면 캡처(headless Chrome DevTools): 테마·예시 버튼·출처 상자·응답 시간 배지 확인. **캡처로 사이드바 "근거 조각" 1,734가 3칸에서 "1,…"로 잘리는 것을 발견** → 2칸(모델·캐시) + 아래 1줄(근거 조각)로 변경, 다시 캡처해 해결 확인

### 회차 3 — diff + 확인 결과 검토 · 판정: APPROVE (Codex)
- 승인 초안·권고와 코드 일치, 사이드바 배치 변경은 실제 캡처 근거로 타당, `ui_check.py`가 지적 시나리오를 실제로 검증, 기존 동작 유지, 규칙 위반 없음 (결과는 정적 검토, 재실행은 안 함)
- 권고(하) → **후속 작업으로 남김**: 배지 내용 자동 검증, 검사 실패 시 종료 코드 0이 아니게
- 커밋: 이 기록과 같은 커밋 (`feat: Streamlit 화면을 프로젝트에 맞게…`)

---

## 9. 항목 선택·항목별 대화 (선택 항목 메타데이터 항상 포함)

### 회차 1 — 초안 검토 · 판정: REQUEST_CHANGES (Codex)
| 심각도 | 지적 | 반영 (v2) |
|---|---|---|
| 중 | 캐시 id가 질문만 해시 → 모델 A·B에 같은 "라이선스는?"을 물으면 B가 A 캐시를 덮어씀 | id = sha256(model_key + 질문) |
| 중 | 요약 조각이 없으면 다른 근거로 그냥 답함 → "항상 포함" 미보장 | 요약이 없으면 LLM 호출·캐시 저장 없이 거절 |
| 하 | 대화 저장소 초기화·대화 키 고정 시점 | `chats`를 맨 앞에서 초기화, `ask()` 시작 시 대화 키 고정 |
| 하 | 확인 항목 부족 | 모델별 같은 질문 캐시, 요약 누락, 검색 0개+요약, 모델 모드 예시 1회 소비, 실패 시 미저장 추가 |
- 확인: `distance=None` 요약 조각은 retrieve 뒤에 넣어 거리 필터·생성·검증·출처·캐시 어디에도 문제 없음 (Codex)

### 회차 2 — 초안 v2 검토 · 판정: REQUEST_CHANGES (Codex)
- 해결: 캐시 id에 model_key 포함, 실행 순서, 확인 항목
- [중 부분 해결] 요약 누락 검사가 캐시 반환 뒤에 있어 캐시 적중이 검사를 우회 → v3: model_id가 있으면 **캐시 조회 전**에 요약 조각을 확인, 없으면 바로 거절. 캐시에 같은 질문이 있는 상태로 검증 추가
- [새 중] 기존 캐시 삭제는 이행에 필수 아님 + 데이터 삭제는 사용자 확인 대상 → v3: **삭제하지 않음** (조회는 model_key where라 id 형식과 무관)

### 회차 3 — 초안 v3 검토 · 판정: APPROVE (Codex)
- 요약 존재 검사를 캐시 조회 앞으로 옮겨 우회 해결, 캐시 삭제 계획 철회, 회귀 확인 추가. 새 중·상 없음

### 구현 + 확인 (Claude)
- 반영: generator(`selected_summary`, `answer(question, model_id=None)`, 선택 모델 요약을 근거 맨 앞에 항상 포함), cache(id = model_key + 질문), streamlit_app(사이드바 맨 위 모델 선택, `chats` 모델별 대화, 모델용 예시, 지금 대화 표시, 대화 지우기는 지금 대화만), ui_check(새 구조 + 7·8·9·14·15), selected_model_check(새: 11·12·v3·13)
- 결과: ui_check 11/11, selected_model_check 4/4, refresh_experiment 10/10, check_metadata 문제 0, 전체 모드(이름 추출) 유지
- 화면 캡처: 선택 상자 문구가 좁은 사이드바에서 잘려 "🔍 전체에서 찾기"로 축약. 모델 선택 → 링크·지금 대화·모델용 예시·출처 1개 답변 확인
- 구현 중 실수(Claude): 치환 스크립트 heredoc 안의 `\n`이 실제 줄바꿈으로 들어가 문법 오류 2번 → Edit로 해당 줄만 수정

### 회차 4 — diff + 결과 검토 · 판정: APPROVE (Codex)
- 승인 초안과 코드 일치, 실험이 지적 시나리오를 실제 검증, 기존 기능 유지
- 권고(하) 2개 → **커밋 전 반영함**: ① 새 HF 링크가 URL을 직접 씀(AGENTS.md "URL은 config에만" 위반) → `config.HF_BASE_URL` ② 실험 정리가 model_key로 넓게 지움 → 만든 id 1개만 계산해 삭제
- 반영 후 재실행에서 발견(Claude): selected_model_check 13번이 두 번째 실행부터 실패 — 첫 실행이 같은 질문을 캐시에 저장해 "검색 0개" 경로를 안 거침 → 13번만 캐시 조회·저장을 잠시 끔. **2회 연속 4/4 PASS**로 반복 가능 확인
- 커밋: 이 기록과 같은 커밋 (`feat: 모델을 골라 질문하고 모델별로 대화를 따로 남기는…`)

---

## 10. LangGraph retrieve/generate 두 노드 + 근거 출처 유형 구분

- 사전 확인(Claude): `uv run --with langgraph==1.2.10`(처음 고려한 버전)이 현재 langchain-core 1.6.12와 동작, 조건 분기·`draw_mermaid()` 확인

### 회차 1 — 초안 검토 · 판정: REQUEST_CHANGES (Codex)
| 심각도 | 지적 | 반영 (v2) |
|---|---|---|
| 중 | 옛 캐시(출처에 kinds 없음)는 유형 표시를 생략 → 출처 유형 표시 누락 | 조회 시 kinds 없는 캐시는 놓침 → 새로 답해 같은 id로 덮어씀(삭제 없음) |
| 중 | ui_check는 answer()를 가짜로 바꿔 그래프·유형 표시를 검증 못 함, 옛 캐시·같은 URL 두 유형 동시 인용 시험 없음 | `scripts/graph_check.py`: 그래프를 실제로 실행하며 노드 실행 기록(stream updates) 확인 + 옛 캐시·두 유형·화면 표시 시험 |
| 하 | 노드 반환 필드 명시 | retrieve: 조기 종료 `result` / 정상 `hits·model_ids·collected`, generate: `result` |
- 확인(Codex): 체크포인터 없이 호출마다 새 state라 이전 result가 다음 호출을 조기 종료시키지 않음. 노드를 generator.py에 두면 테스트의 함수 교체가 유지됨

### 회차 2 — 초안 v2 검토 · 판정: APPROVE (Codex)
- 중 2개·하 1개 해결 확인. 권고(하): 옛 캐시를 "같은 id로 덮어씀"은 **똑같은 질문일 때만** 맞음(비슷한 질문이 적중했다면 새 질문 id로 저장) → 주석에 반영

### 구현 + 확인 (Claude)
- **의존성 판단**: `langgraph==1.2.10`은 설치된 langchain 1.4.6(langgraph>=1.2.12 요구)과 충돌해 `uv add` 실패. 사전 확인(`uv run --with`)은 langchain 없이 돌아 이 충돌을 못 잡았음 → langchain이 이미 깔아 둔 1.2.16을 `langgraph>=1.2.16`으로 직접 명시. 라이브러리 전체를 1.2.10으로 내리는 안(B)은 검증한 동작 전체를 다시 확인해야 해 택하지 않음. 버전 차이는 README에 기록
- 반영: generator(`RagState`, `retrieve_step`·`generate_step`·`route_after_retrieve`, `get_rag_graph`, `answer()`는 그래프 실행만, `SOURCE_KIND`·`source_kind`, build_context에 출처 유형, cited_sources에 `kinds`), cache(kinds 없는 옛 캐시는 놓침), streamlit_app(출처 옆 유형 표시), ui_check(16 출처 유형 표시), scripts/graph_check.py·show_graph.py(새)
- 결과: show_graph 노드 [retrieve, generate] / graph_check 6/6(2회 연속) / ui_check 12/12 / selected_model_check 4/4 / refresh_experiment 10/10 / check_metadata 문제 0 / 실제 질문 3개 변경 전과 같은 답·출처 + 유형
- 구현 중 발견(Claude): graph_check 4번이 두 번째 실행부터 실패할 구조(지난 실행 캐시) → 시작 전에 그 질문 캐시만 지움 (④ 13번과 같은 실수를 반복하지 않게 미리 2회 실행)

### 회차 3 — diff + 결과 검토 · 판정: APPROVE (Codex)
- 승인 초안과 구현 일치, 단계 순서 보존, 옛 캐시 재생성·같은 URL 유형 병합·화면 표시 반영, 실험이 실제 그래프 stream으로 노드 실행을 검증
- 의존성 판단 타당: langchain 1.4.6은 `langgraph>=1.2.12,<1.3.0` 요구 → 1.2.10과 충돌, uv.lock은 1.2.16 고정. 버전 차이는 README에 기록할 것
- 권고(하) → **후속 작업으로 남김**: graph_check는 비슷한 질문 캐시·실제 LLM에 영향을 받아 완전한 재현성에 한계 → 격리 캐시·실패 시 exit 1 / 실험의 모델·경로 상수를 config로
- 커밋: 이 기록과 같은 커밋 (`feat: RAG 파이프라인을 LangGraph retrieve·generate 두 노드로…`)

---

## 11. README 정리

- 작성 전 사실 확인(Claude): 설치 버전, 모델 96·조각 1,734·sha 96/96, 라이선스 집계, `LLM_API_KEY=""`로 앱 실행 → RuntimeError(부분 근거), 검증 스크립트 재실행
- `verify_experiment.py` 재실행에서 오탐 0 → **1**: 출처의 1 million + 4 million을 모델이 더한 "총 5 million"을 출처에 없는 숫자로 판단. LangGraph 변경 전 기록(0)을 그대로 쓰지 않고 새 결과와 한계로 README에 기록

### 회차 1 — 검토 · 판정: REQUEST_CHANGES (Codex)
| 심각도 | 지적 | 반영 |
|---|---|---|
| 중 | `card_data.license` 집계만으로 카드 문서의 이용 조건까지 확인했다고 단정 | 모델 라이선스 표기 / 카드 문서 이용 조건을 구분, `other` 3·표기 없음 5는 미확인**부분**으로 조정 |
| 하 | 준비 스크립트는 openai 37개만 받음 → 96개 재현 방법 | 나머지 59개는 질문으로 외부 수집된 것이라는 설명 추가 |
- 확인(Codex): 수치·검증 결과는 사실 파일과 일치, 실행 명령은 실제 스크립트와 맞음, 기능 설명은 코드와 일치

### 회차 2 — 검토 · 판정: APPROVE (Codex)
- 판정 근거, 모델 라이선스 표기/문서 이용 조건 구분, 37 + 59 구분 모두 해결. 새 중대 문제 없음
- 권고(하) → **후속 작업으로 남김**: 똑같은 96개 재현을 위한 모델 id 목록·수집 질문·기준 시점 기록
- 커밋: 이 기록과 같은 커밋 (`docs: README 정리…`)

---

## 12. 진행 상태·비정상 상황 안내

- 사용자: "계속 진행하고 필요한 게 있으면 요구해" → 남은 보완을 작은 것부터(진행 상태 안내 → 비교표 → 조건 탐색 → 후보 선별 → 컬렉션 분리)
- 현재(Claude 확인): `LLM_API_KEY=""`로 앱 실행 → config의 fail-fast RuntimeError가 import 단계에서 터져 트레이스백 화면

### 회차 1 — 초안 검토 · 판정: REQUEST_CHANGES (Codex)
| 심각도 | 지적 | 반영 (v2) |
|---|---|---|
| 상 | import 전체의 RuntimeError를 잡아 `{e}` 출력 → 다른 모듈 내부 오류도 노출 | 키 누락 전용 `MissingKeyError`(새 `errors.py`) → 고정 안내, 그 밖의 초기화 실패는 내용 없는 일반 안내 |
| 중 | 키 누락 시험은 별도 프로세스에서 최초 import 전에 `LLM_API_KEY=""` (캐시된 config로는 시험 안 됨) | subprocess + env, load_dotenv override=False 유지 |
| 중 | 수집 모델 표시 상한 10은 근거 없는 새 설정값 | 상한 없이 전체 목록(접힌 상자) |
| 하 | set_page_config 한 곳 / st.status 최종 상태 검증 | import 전 한 번 호출 / 성공·캐시·거절·실패 4경로 확인 |
- 확인(Codex): config fail-fast 유지 + UI 경계 안내, 색인 0건에도 외부 수집용 채팅 허용은 적절

### 회차 2 — 초안 v2 검토 · 판정: APPROVE (Codex)
- 상·중 2개·하 해결 확인. 권고(하): "최대 23개"는 검색어 하나당 상한임을 명확히 → 주석에 반영

### 구현 + 확인 (Claude)
- 반영: `errors.py`(새, `MissingKeyError`), config(키 누락 시 MissingKeyError), app(set_page_config를 import 전 한 곳에, import 실패를 키 누락/그 밖으로 나눠 고정 안내 후 st.stop, `st.status` 진행 상태와 결과별 최종 문구, 새로 수집한 모델 전체 목록 접힌 상자, 색인 0건 경고·준비 명령), ui_check(17·17b·18·19·20)
- `st.status` 확인 방법: AppTest가 `at.status`로 label·state를 노출하는 것을 먼저 확인한 뒤 검증 작성
- 결과: ui_check **17/17**(키 누락·초기화 실패는 별도 프로세스, import 전 환경), check_setup은 키 있음 ✅ / `LLM_API_KEY=""` ❌ 설정 오류(MissingKeyError가 RuntimeError 하위라 기존 except 유지), check_metadata 문제 0

### 회차 3 — diff + 결과 검토 · 판정: APPROVE (Codex)
- 승인 초안과 코드 일치, 오류 처리 경로에서 예외 메시지·키 값 직접 출력 없음, 별도 프로세스 시험 유효
- 권고(하) → **커밋 전 반영함**: 남아 있던 예외 클래스 이름 표시 3곳(답변 오류·모델 목록·지식 현황)을 고정 문구로 통일 / ui_check 실패 시 종료 코드 1. (키 마스킹: 테스트는 키 값을 출력하지 않고 포함 여부만 검사)
- 반영 중 실수(Claude): ui_check.py가 CRLF 줄바꿈이라 Python 문자열 치환이 맞지 않아 실패 → Edit 도구로 반영. 재실행 17/17, 종료 코드 0
- 커밋: 이 기록과 같은 커밋 (`feat: 진행 상태와 키 누락·색인 0건 안내…`)

---

## 13. 도메인 특화 기능: 두 모델 비교표

- 설계 이유: 모델을 고르는 실제 결정은 "A와 B 중 무엇을"이고 기준(라이선스·작업 종류·라이브러리·기반 모델·지원 언어·크기)이 정해져 있어 표가 맞음. 질의응답의 비교 질문은 TOP_K를 두 모델이 나눠 써 한쪽 근거가 적던 한계 → 모델마다 따로 검색. 판단이 위험한 조언이 아님
- 사전 확인(Claude): 지금 `verify()`는 표의 행을 검사하지 않음 — "| 파라미터 | 99B | 문서에 없음 |"이 근거 없이 통과

### 회차 1 — 초안 검토 · 판정: REQUEST_CHANGES (Codex)
| 심각도 | 지적 | 반영 (v2) |
|---|---|---|
| 상 | 행 단위 검증은 칸별 근거를 보장 못 함(`| 크기 | 20B [1] | 120B |`에서 [1]에 두 숫자가 있으면 통과) | 칸마다 인용·범위·숫자 + 인용 조각의 model_id가 그 열의 모델인지 검사, 문제 칸은 "확인되지 않음"으로 바꿔 씀 |
| 상 | 비교 캐시와 질의응답 캐시가 같은 모델 집합에서 섞임 | 캐시에 `mode`(qa/compare), 조회 where와 id에 반영. mode 없는 옛 캐시는 놓침(삭제 없음) |
| 중 | 역순 쌍 처리 미정 | 쌍을 정렬해 질문·열 순서·캐시 키 통일 |
| 중 | `verify()`의 NOT_IN_DOCS 건너뛰기가 표 전체를 건너뜀 | 표 검사를 먼저, "문서에 없음" 면제는 그 칸에만. 회귀 사례 8개 |
| 중 | 비교 모드에서도 예시·pending·ask가 돌 수 있음, 이전 비교 결과가 새 쌍처럼 보임 | 질의응답 경로는 질의응답 모드에서만, 비교 모드로 바꾸면 pending 버림, 결과에 쌍 보관 후 같은 쌍일 때만 표시 |
| 하 | 비교 경로도 캐시 전에 두 요약 확인 / 근거량·지연 기록 | 반영 |

### 회차 2 — 초안 v2 검토 · 판정: REQUEST_CHANGES (Codex)
- 해결: 칸별 인용·숫자 검증, 다른 모델 근거 차단, 캐시 분리, 역순 쌍 정규화, 표 우선 검사·칸별 면제, 비교 모드 경로 차단, 캐시 전 요약 확인
- [상·미해결] 인용 조각만 검사하고 **표 머리글의 모델명·순서·열 수는 검증하지 않음** → LLM이 A/B 머리를 뒤집으면 검사를 통과해도 반대 모델 정보로 보임
- 반영(v3): 비교표는 표가 정확히 1개, 머리행이 `["항목", A, B]`(정렬된 쌍)와 정확히 일치해야 함 — 아니면 답 전체를 버리고 거절(어느 열이 어느 모델인지 확신할 수 없으면 보여 주지 않음). 데이터 행은 3칸이 아니면 그 행 제거. 회귀 사례 9~14 추가

### 회차 3 — 초안 v3 검토 · 판정: APPROVE (Codex)
- 머리행 정확 일치·표 1개·행 칸 수 검사로 A/B 뒤집힘 문제 해결 확인. 구현 진행

### 구현 + 확인 (Claude)
- `rag/verify.py`: `verify_table`(칸 단위: 인용·범위·숫자·열 모델 검사, 문제 칸 → "확인되지 않음"; 비교표는 표 1개·머리행 `["항목", A, B]`·행 3칸 아니면 None/행 제거). `split_sentences`는 표 줄을 건너뜀
- `rag/cache.py`·`schema.py`: `mode`(qa/compare) — 조회 where `$and`, id = sha256(mode + model_key + 질문)을 `cache_id()` 한 곳에서. 실험 스크립트의 id 복사본도 `cache.cache_id`로 바꿈
- `rag/generator.py`: `COMPARE_QUESTION`·`COMPARE_ROWS`·`COMPARE_PROMPT`, `RagState.compare`, `retrieve_compare`(두 요약 확인 → 캐시 → 모델마다 요약 1 + 검색 TOP_K-1), generate는 `verify_table` → `verify` 순서(질의응답 표에도 칸 검사), None이면 거절·캐시 저장 없음, `compare_models(a, b)`(정렬)
- `app/streamlit_app.py`: 모드 `segmented_control`(required), 비교 모드에선 채팅 입력·예시 없음·남은 예시 질문 버림, A·B 선택 상자·같은 모델이면 버튼 비활성·`st.status`·결과는 같은 쌍일 때만·라이선스 원문 확인 안내·배지 "문장·칸"
- **구현 중 발견한 기존 버그(질의응답도 해당)**: LLM이 "~다. [2][7]"처럼 마침표 뒤에 띄우고 번호를 쓰면 `split_sentences`가 번호 앞에서 잘라 문장은 "인용 번호 없음"으로 빠지고 `[2][7]`만 남아 출처로 계산됨(비교 2회차 실행에서 표 아래 `[2][7]` 두 줄만 남음). 수정: 인용 번호 앞에서는 나누지 않고(`(?!\[)`), `remove_sentences`가 인용 번호만 남은 줄도 지움. 회귀 사례 15·16
- 확인 결과
  - `compare_check.py`: 규칙 1~16 PASS. 실제 비교 3쌍 모두 표 6행·두 모델 출처·"확인되지 않음" 0칸, 역순 쌍 캐시 적중(0.2초), 요약 없는 모델 → LLM 호출 없이 거절, 비교 캐시는 질의응답 조회에 안 걸림. 첫 비교 2.9~14.1초
  - 알려진 한계: 요약 조각이 지원 언어를 "N개 언어"로만 적어(card_data의 language 개수) Qwen2.5-7B가 "1개 언어"로 나옴 — 근거와는 일치. 언어 코드까지 적으려면 요약 조각 형식 변경 + 재색인 필요(사용자 결정 사항)
  - 회귀: ui_check 22/22(비교 21~25 추가), graph_check 6/6·selected_model_check 4/4(2회 연속), refresh_experiment 10/10, check_metadata 문제 0, verify_experiment 오탐 1 → 0(답변 문구가 실행마다 달라 0~1개)

### 회차 4 — diff + 결과 검토 · 판정: REQUEST_CHANGES (Codex)
| 심각도 | 지적 | 반영 |
|---|---|---|
| 상 | `split_sentences`는 `\|…\|` 모양 줄을 모두 건너뛰는데 `verify_table`은 구분선이 있는 블록만 검사 → 정상 표 뒤의 단독 행 `\| 크기 \| 999B [1] \|`이 어느 검사도 안 받고 표시·캐시됨 | 문장 검사는 **실제 표 블록의 줄만** 건너뜀. 블록 밖 표 모양 줄은 칸 속 "~다."에서 자르지 않고 줄째로 문장 목록에 넣고, `verify`가 "검사할 수 없는 표 줄"로 빼냄. 사례 18·19 |
| 상 | 초안 밖 수정(`(?!\[)`)으로 `20B입니다. [1] 상업적 이용이 가능합니다.`가 한 문장이 돼 뒤 문장이 [1]을 빌려 통과. 공백 둘이면 백트래킹으로 다시 잘림 | 나누기 대신 문장 패턴으로 찾기: "~다/요 + (인용) + 마침표 + (인용)"까지가 한 문장, 다음 문장은 따로. "~다. [n]"·공백 둘·"~다 [n]." 모두 번호가 앞 문장에 붙음. 사례 15(3가지)·17 |
| 중 | 실제 비교 PASS 조건이 행 개수·출처만 봄 | 행 이름이 `COMPARE_ROWS`와 순서까지 같음, 모든 행 3칸, 모든 값 칸이 인용 번호 또는 "문서에 없음"/"확인되지 않음", 인용 번호만 남은 줄 없음을 판정에 포함 |
- 참고: Codex는 읽기 전용 환경에서 uv 캐시 잠금 접근이 거부돼 직접 실행은 못 하고 코드 흐름으로 판단
- 반영 후 확인: compare_check 27/27(규칙 1~19 + 실제 3쌍, 2회 연속, 첫 비교 2.6~3.8초, 확인되지 않음 0칸·남은 번호 줄 0), ui_check 22/22, graph_check 6/6, selected_model_check 4/4, refresh_experiment 10/10, check_metadata 문제 0, verify_experiment 문제 2개 — 둘 다 이번 실행의 LLM 답 문구 때문: "117B(1170억)"(프롬프트 규칙 5 위반, 잡는 게 맞음)·"총 5 million"(기존에 알던 합산 사례). 분리 규칙 변경과 무관

### 회차 5 — 회차 4 반영 diff + 결과 검토 · 판정: APPROVE (Codex)
- 상·중 추가 지적 없음. `SENTENCE`가 인용을 해당 문장에 붙이고 다음 문장을 분리(사례 15~17), 블록 밖 표 모양 줄은 통째로 남겨 `verify`가 제거(18·19), 실제 비교 판정 강화 확인. verify_experiment 2건은 기존 검증 한계로 회귀 아님
- README(비교 흐름·검증 스크립트·한계)·PROGRESS(8-5) 갱신 후 커밋

## 14. 8-6 메타데이터 컬렉션 + 조건 기반 모델 탐색

- 사전 실험(Claude, `scripts/explore_experiment.py`, 임베딩만): 요약 조각 벡터 검색 상위 N개에 정답(raw card_data 규칙)이 몇 개 들어오나 — apache-2.0 텍스트 생성 20개: 10개 후보 9 / 20개 15 / 30개 20, "이미지와 텍스트를 함께 입력" 5개: 40개 후보에서도 4. 영어 메타데이터 문구로 바꾸면 이미지 조건 5/5지만 조합 조건은 18/20으로 떨어짐, 합집합도 약 30개 후보에서 16/20 → "조건에 맞는 전부"는 벡터 검색이 아니라 메타데이터 필터의 일. 조각 메타데이터에 license·pipeline_tag가 없어 메타데이터 컬렉션을 먼저 만들기로 함 (추가만, 기존 데이터 변경 없음)

### 회차 1 — 초안 검토 · 판정: REQUEST_CHANGES (Codex)
| 심각도 | 지적 | 반영 (v2) |
|---|---|---|
| 상 | 조각 저장 후 메타데이터 저장 실패 시 `is_indexed`가 요약 조각만 봐 다시 수집 안 함 | `is_indexed` = 요약 조각 + 메타데이터 문서 + 두 sha 일치. 실패 주입 → 재수집 복구 검증 |
| 상 | 목록에 없는 값을 버리면 조건이 완화됨, 같은 필드 AND·부정 표현 불가, 재확인은 완화된 필터만 봄 | 목록에 없는 값도 유지(0개가 정답), op any/all/none, 필드가 아닌 조건은 unsupported → 결과 없음 |
| 상 | 필터 밖 조건("가벼운")은 인용·숫자 검사로 의미 검증 불가 | 메타데이터 필드로 확인할 수 있는 조건만 지원, 그 밖은 확인 불가 안내. 충족 판정은 코드가 |
| 중 | 갱신 중 sha 불일치 모델이 탐색에 노출 | 두 컬렉션 sha가 다르면 후보에서 제외·수 표시, 실패 주입 검증 |
| 중 | 목록형 필드의 `$in` 의미 불명확 | 모든 필드를 값 목록으로 정규화, 판정은 Python에서 같은 규칙, 누락 값은 any/all/none 모두 불통과 |
| 중 | 정밀도 100%만 보면 늘 빈 결과도 통과 | 정답 있는 조건은 비어 있지 않아야, 부정·AND·목록 밖 값·확인 불가 사례, 색인 확인은 id 집합·sha·필드 값 |
| 중 | 실패·잘림·미확인을 "없음"과 구분 | 상태 ok/none/unsupported/too_many/failed, 새 요청 시 이전 결과 지움 |
| 하 | 실험 스크립트 최상위 실행·상수 | main 가드, config로 |

### 회차 2 — 초안 v2 검토 · 판정: REQUEST_CHANGES (Codex)
| 심각도 | 지적 | 반영 (v3) |
|---|---|---|
| 상 | LLM이 추출에서 조건 일부를 빼고 unsupported도 비우면 그대로 통과 | 해석 확인 단계(CHECK_PROMPT): 코드가 추출 조건을 한국어 문장으로 다시 쓰고 원문과 비교해 빠진·뜻이 다른 부분이 있으면 unsupported. 화면에 해석을 항상 표시. LLM 검사라 "줄이지만 보장하지 않음"으로 기록. 누락·부정 반전·빈 조건 주입 테스트 |
| 상 | 모델이 조건을 만족해도 LLM 이유 문장은 근거 없는 주장일 수 있음 | 이유는 코드가 확인한 필드 값으로 만들고, 선별 LLM은 번호만 반환. 최종 = LLM 선별 ∩ 코드 판정 |
| 중 | 후보는 있는데 LLM 결과가 비거나 전부 탈락한 상태 없음 | `unverified` 상태 추가, none은 코드 판정 0개일 때만(확인 못 한 모델 수 함께) |
| 중 | 상한과 "비어 있지 않아야" 테스트 충돌 | 정답 수 ≤ 상한이면 ok, 초과면 too_many·결과 없음으로 판정 |

### 회차 3 — 초안 v3 검토 · 판정: APPROVE (Codex)
- 회차 2 네 건 해결 확인. [하·권고] 상한 경계는 가짜 후보(상한과 같은 수·하나 많은 수)로도 검증 → 구현에 반영

### 구현 + 확인 (Claude)
- 메타데이터 컬렉션: `config.METADATA_COLLECTION_NAME`, `vectordb.get_metadata_collection()`, `schema.ModelMetadata`·`METADATA_FILTER_FIELDS`, `chunker.field_values`(목록 정규화·소문자)·`build_metadata_record`(요약 문장 + 언어 코드 문장), `indexer.index_metadata`(index_document가 조각 뒤에 호출), `collector.is_indexed`(요약 조각 + 메타데이터 + sha 일치), `refresh.is_current` 4번째 조건, `scripts/index_metadata.py`(raw 96개, 2회 실행 모두 96개·실패 0), `check_metadata.py`에 id 집합·sha·필드 값 대조 추가 → 문제 0
- 탐색: `rag/explore.py` — FILTER_PROMPT(해석) → CHECK_PROMPT(해석 확인) → 코드 판정(any/all/none, 누락 값 불통과, 갱신 미완료 제외) → 상한 → 선별(SELECT_PROMPT, 번호만) → 카드 이유는 코드가 만듦. 상태 ok/none/unverified/unsupported/too_many/failed
- `EXPLORE_CANDIDATES = 20`: 실험(explore_experiment 2부, 2회) 후보 1·5·11·12·20·44개 모두 LLM 선별이 정답 100% 유지, 0.8~1.6초 → 정확도가 아니라 화면 카드 수 문제라 **정책값으로 사용자에게 확인**(2026-10-23, 20개 선택)
- 구현 중 발견: 해석 확인 프롬프트가 처음엔 메타데이터 표기(automatic-speech-recognition)와 한국어(음성 인식)를 다른 뜻으로 봐 올바른 해석 6/11을 거절(오탐) → 프롬프트에 "표기가 달라도 같은 것을 가리키면 같은 뜻" + 표기 예시, 값이 하나면 "~이다"로 문장을 바꿈 → 오탐 0. 예시에 맞춘 것이 아닌지 예시에 없는 표현 3개(라이브러리·기반 모델·일본어)와 주입 2개(모두→하나라도, 조건 누락)를 추가해 확인
- 화면: 모드 "🔎 조건으로 찾기", 예시 3개(결과 20개 이하 조건으로), 해석 표시·카드(이유·출처)·"이 모델에 질문하기" → 질의응답 + selected_model. `mode`의 처음 값을 default 대신 세션 상태로(카드 버튼이 mode를 바꿀 때 Streamlit 경고)
- 확인 결과
  - explore_check: 규칙 R1~R14 + 수집 복구 C1~C3 + 실제 탐색 14개(정답이 있는 10개 모두 정밀도 100%·재현율 100%, apache-2.0 44개 → too_many, GPL → none(정보 없음 5개 함께), "가벼운"·"날씨" → unsupported) + 해석 누락·반전 주입 5개 모두 잡음. 2·4회차 37/37, **3회차 C1 1건 실패**(2차 수집이 added 없음 — 그때는 실패 내용을 출력하지 않아 원인 미확인, 일시적인 임베딩 호출 실패로 추정) → 실패 내용 출력하도록 고치고 복구 확인만 3회 더 실행 모두 PASS
  - 실제 화면(AppTest, 진짜 find_models): "MIT 라이선스가 아닌 음성 인식 모델" → 11개 카드, 카드 버튼 → 질의응답·그 모델
  - 회귀: ui_check 27/27(탐색 26~30 추가), compare_check 27/27, graph_check 6/6, selected_model_check 4/4, refresh_experiment 10/10, check_metadata 문제 0(실험 뒤 남은 문서 없음), verify_experiment 1(기존 "총 5 million")
  - 한계: 해석 확인도 LLM이라 누락을 줄이지만 보장하지 않음. 메타데이터로 확인할 수 없는 조건은 찾지 않음

### 회차 4 — diff + 결과 검토 · 판정: REQUEST_CHANGES (Codex)
| 심각도 | 지적 | 반영 |
|---|---|---|
| 중 | `none` 안내가 정보 없음(unknown)만 보고, 갱신 미완료(stale)만 있으면 "없다"고 단정 | unknown + stale > 0이면 "확인한 모델 중에는 없음, N개는 확인 못 해 단정할 수 없음". ui_check 29b(stale 2·unknown 0) |
| 중 | C2는 실험 모델의 raw가 없어 메타데이터 sha 검사를 지워도 통과 | C2를 따로: 실제 저장 모델로 정상 True 확인 → 메타데이터 컬렉션만 가짜로(sha 다름·없음) False → 되돌리면 True. DB에 쓰지 않음 |
| 중 | explore_check가 import만으로 실제 DB 변경·LLM 호출·종료 | `main()` + `if __name__ == "__main__":` (import 부작용 없음 확인) |
| 하 | ui_check 가짜 출처 URL 하드코딩 | `config.HF_BASE_URL`로 (기존 2곳 포함 3곳) |
- 반영 후: explore_check 37/37(2회 연속, C1 2차 수집 내용 출력 — 둘 다 정상 복구), ui_check 28/28, check_metadata 문제 0. 회차 3의 C1 실패 원인은 그때 출력이 없어 **확인하지 못함**(추정만 남김)

### 회차 5 — 회차 4 반영 diff + 결과 검토 · 판정: APPROVE (Codex)
- 4건 해결 확인(none 안내 unknown+stale, C2가 메타데이터 sha 검사를 실제로 시험, main 가드, URL). 기존 숫자 검증 오탐 1건·회차 3 C1 원인 미확인은 남지만 커밋 차단 사유 아님. (첫 요청은 Codex 쪽 "model is at capacity"로 실패해 다시 요청)
- README(컬렉션 표·화면·검증 스크립트·한계)·PROGRESS(8-6·결정 기록·배운 것) 갱신 후 커밋
