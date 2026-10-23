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
ALL = "__all__"
MODEL_A, MODEL_B = "openai/gpt-oss-20b", "openai/whisper-large-v3"
calls = []    # (질문, model_id)
results = []


def fake_answer(question: str, model_id: str | None = None) -> dict:
    calls.append((question, model_id))
    return {"answer": f"{question}에 대한 답입니다[1].", "cached": False, "removed": 1,
            "collected": {"added": ["x/y"], "skipped": [], "failed": {}},
            "sources": [{"nos": [1], "title": "openai/gpt-oss-20b", "url": "https://huggingface.co/openai/gpt-oss-20b", "model_id": "openai/gpt-oss-20b",
                         "kinds": ["모델 메타데이터", "모델 카드"]}]}


def failing_answer(question: str, model_id: str | None = None) -> dict:
    calls.append((question, model_id))
    raise RuntimeError("주입된 answer 실패")


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'} | {name}" + (f" ({detail})" if detail else ""))


def new_app() -> AppTest:
    calls.clear()
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    return at


def chat(at: AppTest, key: str = ALL) -> list:
    return at.session_state["chats"].get(key, [])


def examples(at: AppTest) -> list[str]:
    return [b.label for b in at.button if b.key and b.key.startswith("example_")]


real_answer, real_ids = generator.answer, collector.indexed_model_ids

# 1. 첫 화면
generator.answer = fake_answer
at = new_app()
check("1 첫 화면: 예시 버튼 4개·모델 선택 상자·사이드바 지표 3개·예외 없음",
      len(examples(at)) == 4 and len(at.sidebar.selectbox) == 1 and len(at.sidebar.metric) == 3 and not at.exception,
      f"예시 {len(examples(at))}, 선택 상자 {len(at.sidebar.selectbox)}, 지표 {len(at.sidebar.metric)}")

# 2. 예시 버튼 → 답변·출처·대화 저장
at.button(key="example_0").click().run()
check("2 예시 클릭 → 답변·출처 상자·전체 대화 2개",
      len(chat(at)) == 2 and calls == [(chat(at)[0]["content"], None)] and any("출처" in e.label for e in at.expander) and not at.exception,
      f"호출 {calls}, 상자 {[e.label for e in at.expander]}")

# 3. 예시 처리 중 예외 → 에러, 기록 없음, 다음 rerun에서 재요청 없음, 사이드바는 그려짐
generator.answer = failing_answer
at = new_app()
at.button(key="example_1").click().run()
first = (len(at.error) == 1, len(chat(at)) == 0, len(calls) == 1, len(at.sidebar.metric) == 3)
at.run()
check("3 예외 → 에러·기록 없음·재요청 없음·사이드바 유지", all(first) and len(calls) == 1, f"{first}, rerun 뒤 호출 {len(calls)}")

# 4. 예시가 대기 중인데 직접 입력 → 직접 입력만 처리, 예시는 버려짐
generator.answer = fake_answer
at = new_app()
at.session_state["pending_question"] = "예시 질문"
at.chat_input[0].set_value("직접 입력한 질문").run()
at.run()
check("4 직접 입력 우선·예시 폐기", calls == [("직접 입력한 질문", None)] and "pending_question" not in at.session_state, f"호출 {calls}")

# 5. 대화 지우기 → 0개, 재요청 없음
at.button(key=[b.key for b in at.sidebar.button][0]).click().run()
check("5 대화 지우기", len(chat(at)) == 0 and len(calls) == 1, f"호출 {len(calls)}")

# 6. 통계 조회 실패 → 사이드바 안내, 채팅은 계속 (모델 목록도 같은 함수라 함께 실패 → 전체 모드로 계속)
collector.indexed_model_ids = lambda: (_ for _ in ()).throw(RuntimeError("주입된 통계 실패"))
at = new_app()
note = any("지식 현황을 불러오지 못했어요" in c.value for c in at.sidebar.caption)
list_note = any("모델 목록을 불러오지 못했어요" in c.value for c in at.sidebar.caption)
at.chat_input[0].set_value("통계 실패 중 질문").run()
check("6 통계·모델 목록 실패 → 안내·전체 모드로 채팅 계속",
      note and list_note and len(at.chat_input) == 1 and len(chat(at)) == 2 and not at.exception)
collector.indexed_model_ids = real_ids

# 7·8. 모델별 대화 분리 + answer에 model_id 전달
at = new_app()
at.sidebar.selectbox[0].select(MODEL_A).run()
a_examples = examples(at)
at.chat_input[0].set_value("라이선스는 뭐야?").run()
a_after = len(chat(at, MODEL_A))
at.sidebar.selectbox[0].select(MODEL_B).run()
b_empty, b_examples = len(chat(at, MODEL_B)) == 0, examples(at)
at.sidebar.selectbox[0].select(MODEL_A).run()
check("7 모델별 대화 분리: A 질문 → B는 빈 대화·B용 예시 → A로 돌아오면 그대로",
      a_after == 2 and b_empty and "whisper-large-v3" in b_examples[0] and "gpt-oss-20b" in a_examples[0]
      and len(chat(at, MODEL_A)) == 2 and len(chat(at, ALL)) == 0,
      f"A {a_after}, B 예시 {b_examples[:1]}")
check("8 모델 선택 시 answer(model_id=A)", calls == [("라이선스는 뭐야?", MODEL_A)], f"호출 {calls}")

# 9. 대화 지우기 → 지금 대화(A)만, 전체 대화는 남음
at.sidebar.selectbox[0].select(None).run()
at.chat_input[0].set_value("전체 질문").run()
at.sidebar.selectbox[0].select(MODEL_A).run()
at.button(key=[b.key for b in at.sidebar.button][0]).click().run()
check("9 대화 지우기는 지금 대화만", len(chat(at, MODEL_A)) == 0 and len(chat(at, ALL)) == 2)

# 14. 모델 모드 예시 버튼도 1회 소비
at = new_app()
at.sidebar.selectbox[0].select(MODEL_B).run()
at.button(key="example_0").click().run()
at.run()
check("14 모델 모드 예시 1회 소비", len(calls) == 1 and calls[0][1] == MODEL_B and len(chat(at, MODEL_B)) == 2, f"호출 {calls}")

# 15. 모델 모드에서 답변 실패 → 그 모델 대화에 기록 안 됨
generator.answer = failing_answer
at = new_app()
at.sidebar.selectbox[0].select(MODEL_A).run()
at.chat_input[0].set_value("실패할 질문").run()
check("15 모델 모드 실패 → 기록 없음", len(chat(at, MODEL_A)) == 0 and len(at.error) == 1)

# 16. 출처 유형 표시 (항목 메타데이터와 외부 문서를 구분해 표시)
generator.answer = fake_answer
at = new_app()
at.chat_input[0].set_value("유형 표시 질문").run()
shown = [m.value for m in at.markdown if "모델 메타데이터·모델 카드" in m.value]
check("16 출처 유형 표시", len(shown) == 1, f"{shown[:1]}")

generator.answer, collector.indexed_model_ids = real_answer, real_ids
print(f"\n결과: {sum(results)}/{len(results)} PASS")
