"""
Streamlit 화면 동작 확인 (streamlit.testing.v1.AppTest). answer()와 통계는 가짜로 바꿔 빠르게 돈다.
  uv run python scripts/ui_check.py
"""
from streamlit.testing.v1 import AppTest

from huggingfacerag import config
import huggingfacerag.ingest.collector as collector
import huggingfacerag.rag.generator as generator

# AppTest는 상대 경로를 이 파일 기준으로 찾으므로 루트 기준 절대 경로로
APP = str(config.ROOT_DIR / "app" / "streamlit_app.py")
calls = []
results = []


def fake_answer(question: str) -> dict:
    calls.append(question)
    return {"answer": f"{question}에 대한 답입니다[1].", "cached": False, "removed": 1,
            "collected": {"added": ["x/y"], "skipped": [], "failed": {}},
            "sources": [{"nos": [1], "title": "openai/gpt-oss-20b", "url": "https://huggingface.co/openai/gpt-oss-20b", "model_id": "openai/gpt-oss-20b"}]}


def failing_answer(question: str) -> dict:
    calls.append(question)
    raise RuntimeError("주입된 answer 실패")


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'} | {name}" + (f" ({detail})" if detail else ""))


def new_app() -> AppTest:
    calls.clear()
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    return at


real_answer, real_ids = generator.answer, collector.indexed_model_ids

# 1. 첫 화면
generator.answer = fake_answer
at = new_app()
examples = [b for b in at.button if b.key and b.key.startswith("example_")]
check("1 첫 화면: 예시 버튼 4개·사이드바 지표 3개·예외 없음",
      len(examples) == 4 and len(at.sidebar.metric) == 3 and not at.exception, f"버튼 {len(examples)}, 지표 {len(at.sidebar.metric)}")

# 2. 예시 버튼 → 답변·출처·대화 저장
at.button(key="example_0").click().run()
msgs = at.session_state["messages"]
check("2 예시 클릭 → 답변·출처 상자·대화 2개",
      len(msgs) == 2 and calls == [msgs[0]["content"]] and any("출처" in e.label for e in at.expander) and not at.exception,
      f"answer 호출 {len(calls)}, 상자 {[e.label for e in at.expander]}")

# 3. 예시 처리 중 예외 → 에러, 기록 없음, 다음 rerun에서 재요청 없음, 사이드바는 그려짐
generator.answer = failing_answer
at = new_app()
at.button(key="example_1").click().run()
first = (len(at.error) == 1, len(at.session_state["messages"]) == 0, len(calls) == 1, len(at.sidebar.metric) == 3)
at.run()
check("3 예외 → 에러·기록 없음·재요청 없음·사이드바 유지", all(first) and len(calls) == 1, f"{first}, rerun 뒤 호출 {len(calls)}")

# 4. 예시가 대기 중인데 직접 입력 → 직접 입력만 처리, 예시는 버려짐
generator.answer = fake_answer
at = new_app()
at.session_state["pending_question"] = "예시 질문"
at.chat_input[0].set_value("직접 입력한 질문").run()
at.run()
check("4 직접 입력 우선·예시 폐기", calls == ["직접 입력한 질문"] and "pending_question" not in at.session_state, f"호출 {calls}")

# 5. 대화 지우기 → 0개, 재요청 없음
at.button(key=[b.key for b in at.sidebar.button][0]).click().run()
check("5 대화 지우기", len(at.session_state["messages"]) == 0 and calls == ["직접 입력한 질문"], f"호출 {len(calls)}")

# 6. 통계 조회 실패 → 사이드바 안내, 채팅은 계속
collector.indexed_model_ids = lambda: (_ for _ in ()).throw(RuntimeError("주입된 통계 실패"))
at = new_app()
note = any("지식 현황을 불러오지 못했어요" in c.value for c in at.sidebar.caption)
at.chat_input[0].set_value("통계 실패 중 질문").run()
check("6 통계 실패 → 안내·채팅 계속", note and len(at.chat_input) == 1 and len(at.session_state["messages"]) == 2 and not at.exception)

generator.answer, collector.indexed_model_ids = real_answer, real_ids
print(f"\n결과: {sum(results)}/{len(results)} PASS")
