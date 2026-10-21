# 진행 상황

마지막 업데이트: 2026-10-21

## 다음에 할 일 (여기부터 이어서)

1. **1-5 과제**: 문서 1개(HF 모델 카드 / 웹 검색 결과 / 업로드 파일)를 모두 담는 필드 목록을 표로 설계
   - 표 형식: 필드 이름 | 예시 값 | 왜 필요한가 | 셋 중 없을 수도 있는가
   - 생각할 것: 근거 표시에 필요한 것, 미리 넣은 문서와 검색으로 얻은 문서 구분, 웹 문서의 최신성, 내용 변경 감지, 업로드 파일의 `model_id`

## 커리큘럼

### 0단계: 환경
- [x] Git Bash PATH 문제 해결 (`/usr/bin` 누락 → `cygpath`/`sed` 없음)
- [x] Streamlit은 `streamlit run`으로 실행 (`python`으로 실행하면 bare mode)
- [x] uv로 의존성 관리 전환 (`uv add`, `uv sync`, `uv run`)
- [x] 프로젝트 구조 정리: `.env` 루트로 이동, `.env.example` 추가, 실행 스크립트는 `scripts/`로
- [x] AI 에이전트 규칙: `AGENTS.md`(공통), `CLAUDE.md`, `.claude/skills/tutor/SKILL.md`
- [x] `requirements.txt` 삭제 (PowerShell 리다이렉트로 UTF-16이 되어 깨져 있었음. 필요하면 `uv export --no-hashes -o requirements.txt`)
- [x] `.gitignore`에 `data/` 추가

### 1단계: 기반 (config, llm, schema)
- [x] 1-1. config.py 경로 설정: `Path(__file__).resolve().parents[2]`로 루트 계산, 루트와 `scripts/` 양쪽에서 실행해도 같은 경로 확인
- [x] 1-2. API 키 설정: `os.getenv`로 한 번 읽고 없으면 `RuntimeError` (fail-fast)
- [x] 1-3. 모델·타임아웃 설정: `CHAT_MODEL`, `EMBEDDING_MODEL`, `CHAT_TIMEOUT` (측정 근거로 결정)
- [x] 1-4. llm.py: `get_chat_model()`, `get_embeddings()` + `@lru_cache` (`a is b` → True 확인), `temperature` 제거
- [ ] 1-5. schema.py: **현재 단계.** HF API 탐색 코드는 `scripts/explore.py`로 분리 완료 → 필드 설계 과제 진행 중
- [ ] 1-6. `scripts/check_setup.py`로 1단계 전체 확인 (파일은 있고 내용은 비어 있음)

### 2단계: 내부 RAG
- [ ] vectordb.py, ingest/(loaders, chunker, indexer), retriever, generator, cli seed/ask
- [ ] `TOP_K`, `SIM_THRESHOLD`, `MIN_HITS`는 실험으로 정하기

### 3단계: Streamlit UI
### 4단계: 외부 검색 → 저장 → 재질문 시 내부로 답변
### 5단계: 답변 캐시 (`CACHE_THRESHOLD`는 실험으로 정하기)
### 6단계: 근거 검증, 파일 업로드, 만료 처리

## 결정 기록 (값과 근거)

| 날짜 | 항목 | 값 | 근거 |
|---|---|---|---|
| 2026-10-21 | 주제 | HF 모델(우선 `openai` 조직) RAG | 데이터를 API로 받기 쉽고, 메타데이터가 구조화되어 있으며, LLM이 모르는 최신 정보라 RAG 효과가 잘 보임 |
| 2026-10-21 | 수집 범위 | 전체(약 300만 개) 대신 좁은 범위 | 전체는 API 제한 때문에 수일 소요. 학습 목적이면 수백~수만 개로 충분 |
| 2026-10-21 | 패키지 관리 | uv | 의존성이 `pyproject.toml`·`uv.lock`에 자동 기록되고, activate 없이 `uv run` 사용 가능 |
| 2026-10-21 | 루트 경로 | `parents[2]` | config.py 위치가 고정이라 충분. 파일을 옮기면 조용히 틀어지므로 주석으로 경고 |
| 2026-10-21 | `CHAT_MODEL` | gpt-5-nano | API에서 동작 확인. 추론 모델이라 짧은 질문도 3~5초 |
| 2026-10-21 | `CHAT_TIMEOUT` | 60초 | 짧은 질문 3~5초, 긴 답변 30~40초(최대 32.2초) 측정 → 여유 포함 |
| 2026-10-21 | `EMBEDDING_MODEL` | text-embedding-3-small | API에서 동작 확인, 1536차원, 약 0.4초 |
| 2026-10-21 | temperature | 지정 안 함 | gpt-5-nano는 미지원(API 직접 호출 시 400). LangChain은 경고 없이 삭제함 (`langchain_openai/chat_models/base.py` `validate_temperature`). 적용되지 않는 설정은 코드에 남기지 않는다 |
| 2026-10-21 | 타임아웃 분리 | 필요할 때 추가 | 성격이 다른 작업(채팅 30초 vs 임베딩 0.4초)은 따로 둔다. 단, 쓰이기 전엔 만들지 않는다(YAGNI) |
| 2026-10-21 | 상수 이름 | "무엇에 쓰는가" 기준 (`CHAT_*`, `EMBEDDING_*`) | `REASONING_TIMEOUT`은 모델의 동작 방식이라 모델을 바꾸면 어색해짐 |

## 메타데이터 탐색 메모 (1-5 참고용)

- 메타데이터 출처 3곳: 모델 페이지(UI) / 모델 카드 YAML(`card_data`) / Hub API 응답
- `BAAI/bge-m3`: 다국어 모델인데 `card_data.language`가 `None` → **메타데이터는 자주 비어 있다.** 다른 필드(`tags`)에서 보충하고, 없어도 에러가 나지 않게 설계
- `tags`에는 `arxiv:`, `license:`, `region:` 같은 접두어로 여러 종류가 섞여 있음
- `downloads`·`likes`는 매일 바뀌는 값이라 카드 본문(임베딩 대상)과 분리해서 관리

## 배운 것

- 상대경로는 실행 위치에 따라 달라진다 → `__file__` 기준으로 계산한다.
- 설정 문제는 시작할 때 이유가 보이게 즉시 실패시킨다 (fail-fast). `os.getenv`는 없으면 `None`을 주고 조용히 진행된다.
- config의 목적은 설정 개수를 줄이는 게 아니라 **한 곳에 모으는 것**이다.
- 임베딩과 채팅은 별개의 작업이다. 임베딩은 문서를 찾는 데 쓰고, 채팅 모델에는 찾은 문서의 원문 글자를 넣는다. 호출 순서를 바꿔도 빨라지지 않는다.
- RAG 자체는 속도를 높이지 않는다(오히려 약간 느려짐). 속도를 높이는 건 답변 캐시다.
- `@lru_cache`: 처음 만든 객체를 기억해 두었다가 재사용한다. import는 파일 맨 위, 데코레이터는 함수 바로 위에 괄호 없이.
- 모듈 최상위 코드는 import할 때마다 실행된다 → 테스트 코드는 `scripts/`에.
- "에러가 안 났다" ≠ "설정이 적용됐다". **print로 값 확인 → 로그로 실제 요청 확인 → 소스 코드 읽기** 순서로 좁혀 간다.
- 문서의 예시(docstring)는 일반적인 경우 기준이다. 예외 처리는 소스 코드 안에 숨어 있다.
