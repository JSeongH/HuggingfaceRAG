# 진행 상황

마지막 업데이트: 2026-10-22

## 다음에 할 일 (여기부터 이어서)

**기간: 2026-10-21 ~ 2026-10-23.** 진행 방식은 원래대로(힌트 → 직접 작성 → 리뷰). Claude는 마감을 고려해 조언하고, 막히면 사용자가 요청할 때만 더 구체적으로 돕는다. 범위는 6단계까지.

1. **2-3 과제**: 질문으로 검색(`search/retriever.py`), `TOP_K`·`SIM_THRESHOLD` 실험, `CHUNK_SIZE` 확정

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
- [x] 1-5. 메타데이터 방향 결정: 최소 필드로 시작하고 기능이 필요할 때 추가 (아래 결정 기록). `schema.py`는 2단계 저장 코드와 함께 작성
- [x] 1-6. `scripts/check_setup.py`: 필수 폴더 ❌ / 나중에 생기는 폴더 ⚠️ 구분, 키 검사는 config import 에러로 대신, `all()`로 종합 판단, 실패 시 `exit(1)`
- [x] 1단계 정리: 안 쓰는 `HF_MODEL_URL`, `WIKI_CONTACT`, `scripts/main.py` 삭제. `measure_latency.py`의 OpenAI 직접 호출 이유 주석

### 2단계: 내부 RAG
- [x] 2-1. 수집: `ingest/loaders.py` + `scripts/collect.py` → 39개 중 37개 저장 (jukebox 2개는 README 없음, 404)
- [x] 2-2. 청크 + 저장: `chunker.py`(split_document) → `vectordb.py`(get_collection) → `indexer.py`(index_document) + `scripts/index_raw.py`. 37개 문서 → 509청크, 두 번 실행해도 509 (고정 id + upsert)
- [ ] 2-3. 검색: `search/retriever.py`, `TOP_K`·`SIM_THRESHOLD` 실험 **← 현재**
- [ ] 2-4. 근거 달린 답변: `rag/generator.py`, 근거 없으면 거절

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
| 2026-10-22 | 메타데이터 설계 방식 | 최소 필드로 시작(`model_id`, 출처 URL, 제목), 기능이 필요로 할 때 추가 | 미리 전부 설계하려니 상상에 의존하게 됨. 데이터가 적고(openai 39개) 임베딩이 싸서(약 0.4초/건) 나중에 다시 저장하는 비용이 작음. 출처 URL·제목은 요구사항 2(근거 필수) 때문에 처음부터 필요 |
| 2026-10-22 | API 원본 보관 | `data/raw/`에 응답 JSON 통째로 저장 | 필드를 나중에 추가할 때 HF를 다시 호출하지 않고 원본에서 꺼내기 위해 |
| 2026-10-22 | `downloads`·`likes` | 처음엔 넣지 않음 | 답변 근거로 쓰이지 않고, 매일 바뀌어 저장하면 곧 틀린 값이 됨 |
| 2026-10-22 | 진행 방식 | 원래 방식 유지 + 시간 제약 고려 조언 | 사용자가 직접 작성하며 배우는 것을 우선. 막히면 사용자가 요청 |
| 2026-10-22 | 벡터 DB | chromadb 직접 사용 (임베딩은 `get_embeddings()`로 직접 계산해 전달) | 이미 설치됨. Chroma 기본 임베딩 함수를 쓰면 우리 모델과 차원이 달라짐 |
| 2026-10-22 | raw 파일 이름 | `model_id`의 `/` → `--` | HF 캐시와 같은 방식. HF는 이름에 `--`를 금지해서 되돌릴 때 헷갈리지 않음. `.`은 이름에 쓰일 수 있고(`Qwen2.5`) `\`는 Windows 경로 구분자 |
| 2026-10-22 | 모델 카드 본문 | `card.text` (YAML 제외) | `card.content`는 YAML 포함 → `card_data`와 중복되고 widget URL 같은 잡음이 임베딩됨 |
| 2026-10-22 | `HF_BASE_URL` | `https://huggingface.co/` | `model_id`에 조직 이름이 이미 들어 있음. 틀린 값은 쓰는 쪽에서 보정하지 말고 값 자체를 고친다 |
| 2026-10-22 | `CHUNK_SIZE` / `CHUNK_OVERLAP` | 1000 / 100 (임시) | whisper 카드 실험: 300 → 102개(맥락 부족), 1000 → 27개, 3000 → 8개(주제 섞임). 2-3 검색 실험 후 확정 |
| 2026-10-22 | `COLLECTION_NAME` | `model_documents` | 역할(근거 문서)이 드러나게. 5단계 캐시 컬렉션(`answer_cache` 예정)과 구분. 대소문자 섞으면 다른 컬렉션이 되므로 소문자 |
| 2026-10-22 | 청크 id | `{model_id}::{chunk_index}` | 다시 실행해도 같은 id → upsert가 덮어씀 (중복 없음 확인) |
| 2026-10-22 | 임베딩 단위 | 문서마다 `embed_documents` | 한 번에 보내다 실패하면 전부 다시 해야 함. 실패한 문서만 건너뜀 |
| 2026-10-21 | 상수 이름 | "무엇에 쓰는가" 기준 (`CHAT_*`, `EMBEDDING_*`) | `REASONING_TIMEOUT`은 모델의 동작 방식이라 모델을 바꾸면 어색해짐 |

## 메타데이터 탐색 메모 (1-5 참고용)

- 메타데이터 출처 3곳: 모델 페이지(UI) / 모델 카드 YAML(`card_data`) / Hub API 응답
- `BAAI/bge-m3`: 다국어 모델인데 `card_data.language`가 `None` → **메타데이터는 자주 비어 있다.** 다른 필드(`tags`)에서 보충하고, 없어도 에러가 나지 않게 설계
- `tags`에는 `arxiv:`, `license:`, `region:` 같은 접두어로 여러 종류가 섞여 있음
- `downloads`·`likes`는 매일 바뀌는 값이라 카드 본문(임베딩 대상)과 분리해서 관리
- openai 모델 39개 조사(2026-10-22): `card_data.pipeline_tag` 비어 있음 20개(있을 땐 API 값과 100% 일치), `language` 비어 있음 27개, `license` 비어 있음 6개, `widget` 있음 16개(데모 입력 예시라 근거로 쓸 일 거의 없음)
- 필드를 추가할 때 쓸 대체 규칙: 카드 값 우선 → 없으면 `pipeline_tag`는 API 속성, `license`는 태그의 `license:` 접두어, `language`는 태그 속 접두어 없는 언어 코드(`en`, `ko`...)에서. **필드마다 대체 출처가 다르다**
- `card_data.tags`(작성자가 쓴 몇 개) ≠ API `tags`(허브가 자동으로 붙인 100여 개 포함). 요약/상세 관계가 아니다
- chromadb 1.5.9 확인: 메타데이터에 리스트·None 넣기 가능. 컬렉션 이름은 3자 이상. 기본 임베딩 함수가 자동으로 붙음
- 카드 본문 길이(2026-10-22): 최소 761자(clip-vit-large-patch14-336) ~ 최대 20,916자(whisper-large-v3). 짧은 카드로는 답하기 어려움 → 4단계 외부 검색의 필요성
- 알려진 문제: 청크 수가 줄면 남는 옛 청크(예: 15~19번)는 upsert로 지워지지 않음 → 6단계 만료/재수집 때 문서 단위로 삭제 후 저장 필요
- 0은 빈 값이 아니다: `downloads=0`을 `if not value`로 판단하면 덮어쓰게 됨
- 원본 수정 시각(`lastModified`) ≠ 수집 시각. HF는 `sha`로, 웹·업로드는 본문 해시로 변경 감지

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
- 메타데이터 필드는 "나중에 어떤 질문에 답해야 하는가"에서 거꾸로 정한다. 질문이 없으면 필드도 필요 없다.
- 바꾸는 비용이 작으면 작게 시작해서 써 보며 늘리는 게 낫다. 단, 원본은 보관해 둔다.
- 확인 스크립트는 확인만 한다. 반드시 있어야 하는 것(❌)과 나중에 생기는 것(⚠️)을 구분한다. 실패해도 "정상"이라고 말하는 확인 스크립트는 없는 것보다 위험하다.
- `if 리스트:`는 "비어 있지 않은가"를 묻는다. "모두 참인가"는 `all()`.
- `dict(x)`는 `x`에 `keys()`가 없으면 `x[0]`, `x[1]`...로 꺼내려 한다. 딕셔너리처럼 보여도 딕셔너리가 아닐 수 있다 → 라이브러리가 주는 `to_dict()`를 쓴다.
- 전부 실패하면 데이터가 아니라 코드 문제다. `except Exception`으로 넓게 잡을 땐 에러 메시지까지 출력한다.
- "아무 일도 안 일어남" = 반복할 대상이 비어 있는 경우가 많다. 개수부터 출력해 본다.
- 상수 하나를 두 용도로 쓰다가 한쪽에 맞춰 고치면 다른 쪽이 깨진다.
- Chroma는 거리(distance)를 돌려준다. cosine에서 `거리 = 1 - 유사도`, **작을수록 비슷**.
- Chroma 컬렉션에는 기본 임베딩 함수가 붙어 있다. `embeddings=`를 직접 넘기지 않으면 에러 없이 다른 모델(384차원)로 저장된다.
- 함수를 지나며 데이터 모양이 바뀐다: 문서 dict(`text`, `card_data`...) → 청크 dict(`id`, `text`, `metadata`). 키가 어디서 생겼는지 따라가 본다.
- 에러는 맨 아래 줄부터 읽고, 위로 올라가며 **내 파일**의 줄을 찾는다.
