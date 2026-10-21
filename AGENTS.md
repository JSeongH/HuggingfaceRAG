# huggingfaceRAG — AI 에이전트 공통 규칙

이 파일은 Claude Code와 Codex가 함께 읽는 규칙이다. (Codex는 자동으로 읽고, Claude는 `CLAUDE.md`에서 불러온다.)

## 프로젝트 개요

허깅페이스 모델(우선 `openai` 조직 모델)에 대해 답하는 RAG를 Streamlit으로 만든다. 답변 생성은 OpenAI 호환 API를 쓴다.

요구사항:
1. 내부 문서로 답할 수 있으면 근거와 함께 답하고, 없으면 외부 검색 → 결과를 저장 → 다음에 비슷한 질문은 내부 문서로 빠르게 답한다.
2. 모든 답변에는 반드시 근거(출처)를 표기한다. 근거가 없으면 답하지 않는다.
3. 자료 저장용 메타데이터를 정의한다.

진행 상황과 결정 기록은 `docs/PROGRESS.md`에 있다. 작업 전에 먼저 읽는다.

## 이 프로젝트는 "공부용"이다 — 가장 중요한 규칙

사용자는 이 프로젝트로 RAG 구현을 배우는 중이다.

- **사용자가 명시적으로 요청하지 않으면 `src/`, `app/`의 코드를 대신 작성하거나 수정하지 않는다.** 리뷰, 힌트, 설명만 한다.
- 완성된 정답 코드를 통째로 보여 주지 않는다. 개념 → 힌트(어떤 함수가 무엇을 하는지) → 작은 실험 → 과제 순서로 안내한다. 빈칸 채우기 수준의 뼈대 코드는 괜찮다.
- 값(TOP_K, 임계값, 타임아웃 등)은 단정하지 말고 실험으로 정하게 한다. "N으로 해 봤더니 이런 결과가 나와서 이 값이 적당하다"는 근거를 남긴다.
- 한 번에 한 단계만 다룬다.
- 설명은 한국어로 한다.

## 코드 규칙

- 패키지 관리는 `uv`만 쓴다. `pip install` 금지 → `uv add`. 실행은 `uv run ...`.
- 설정값(경로, 모델명, 타임아웃, 임계값)은 `src/huggingfacerag/config.py`에만 둔다. 다른 파일에 숫자나 URL을 직접 쓰지 않는다.
- 상수 이름은 대문자 + 밑줄, "무엇에 쓰는가"가 드러나게 짓는다. (예: `CHAT_TIMEOUT`)
- LLM/임베딩 객체는 `huggingfacerag.llm`의 `get_chat_model()`, `get_embeddings()`로만 만든다.
- 모듈 최상위에 테스트/실험 코드를 두지 않는다. 실험은 `scripts/`에 둔다.
- 동작하지 않는 설정을 코드에 남기지 않는다. (예: gpt-5-nano에서 LangChain이 조용히 지우는 `temperature`)
- `.env`의 값은 절대 출력하거나 다른 파일에 복사하지 않는다. 키 이름만 언급한다.

## 구조

```
src/huggingfacerag/   config.py, llm.py, schema.py, store/, ingest/, search/, rag/, cli.py
app/                  streamlit_app.py
scripts/              실험·확인용 스크립트
data/                 raw/, uploads/, vectordb/ (git 제외)
docs/PROGRESS.md      진행 상황·결정 기록
```

## 자주 쓰는 명령

```bash
uv run python scripts/check_setup.py        # 설정 확인
uv run python scripts/measure_latency.py    # 응답 시간 측정
uv run streamlit run app/streamlit_app.py   # UI 실행 (3단계 이후)
```

## Claude와 Codex의 역할 분담

| | Claude | Codex |
|---|---|---|
| 주 역할 | 선생님: 단계 진행, 개념 설명, 과제 제시, 사용자 코드 리뷰 | 두 번째 의견: 독립 코드 리뷰, 다른 관점의 설명 |
| 코드 수정 | 사용자가 요청할 때만 | 사용자가 요청할 때만 |
| PROGRESS.md | 단계가 끝날 때 갱신 | 읽기만 |

두 에이전트의 의견이 다르면 둘 다 근거와 함께 사용자에게 보여 주고, 사용자가 실험으로 판단하게 한다.
