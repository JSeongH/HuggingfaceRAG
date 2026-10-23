"""
Streamlit 화면 동작 확인 (streamlit.testing.v1.AppTest). answer()와 통계는 가짜로 바꿔 빠르게 돈다.
  uv run python scripts/ui_check.py
"""
import os
import subprocess
import sys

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
            "sources": [{"nos": [1], "title": "openai/gpt-oss-20b", "url": f"{config.HF_BASE_URL}openai/gpt-oss-20b", "model_id": "openai/gpt-oss-20b",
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

# 17·17b. 키 누락·그 밖의 초기화 실패 → 고정 안내, 트레이스백·내부 내용 없음
#   별도 프로세스: config를 처음 import하기 전에 환경을 바꿔야 시험이 된다(이 프로세스는 이미 config를 읽음)
CHILD = """
import sys
from streamlit.testing.v1 import AppTest
if sys.argv[1] == "init_fail":
    sys.modules["huggingfacerag.rag.generator"] = None   # import를 실패시킨다 (ImportError)
at = AppTest.from_file(sys.argv[2], default_timeout=60)
at.run()
print("EXC", len(at.exception))
print("ERR", "|".join(e.value for e in at.error))
print("CHAT", len(at.chat_input))
"""
for case, expect in [("no_key", "LLM_API_KEY가 설정되지 않았습니다"), ("init_fail", "앱을 초기화하지 못했습니다")]:
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    if case == "no_key":
        env["LLM_API_KEY"] = ""   # load_dotenv는 이미 있는 환경변수(빈 값 포함)를 덮어쓰지 않는다
    out = subprocess.run([sys.executable, "-c", CHILD, case, APP], env=env, capture_output=True, text=True, encoding="utf-8").stdout
    lines = dict(line.split(" ", 1) for line in out.splitlines() if line[:3] in ("EXC", "ERR", "CHA"))
    errors = lines.get("ERR", "")
    leaked = any(word in errors for word in ("Traceback", "ImportError", "RuntimeError", "File \"", config.LLM_API_KEY))
    name = "17 키 누락" if case == "no_key" else "17b 그 밖의 초기화 실패"
    check(f"{name} → 고정 안내·예외 없음·내부 내용 없음",
          lines.get("EXC") == "0" and expect in errors and not leaked and lines.get("CHAT") == "0", f"{errors!r}")

# 18. 근거 조각 0건 → 경고 + 준비 명령, 채팅은 계속
import huggingfacerag.store.vectordb as vectordb
real_get_collection = vectordb.get_collection
class EmptyCollection:
    def count(self):
        return 0
vectordb.get_collection = lambda: EmptyCollection()
generator.answer = fake_answer
at = new_app()
warned = any("저장된 근거 문서가 없습니다" in w.value for w in at.warning)
has_cmd = any("index_raw.py" in c.value for c in at.code)
check("18 색인 0건 → 경고·준비 명령·채팅 입력창", warned and has_cmd and len(at.chat_input) == 1)
vectordb.get_collection = real_get_collection

# 19. 외부 수집 답 → 수집 모델 목록(접힌 상자), 다시 그려도 유지
at = new_app()
at.chat_input[0].set_value("수집이 일어나는 질문").run()
first = [e.label for e in at.expander if "새로 수집한 모델" in e.label]
at.run()
again = [e.label for e in at.expander if "새로 수집한 모델" in e.label]
check("19 수집 모델 목록 표시·다시 그려도 유지", first == ["🔎 새로 수집한 모델 1개"] and again == first, f"{first} / {again}")

# 20. 진행 상태 최종 문구·상태: 수집 / 캐시 / 거절 / 실패
def run_with(fake):
    generator.answer = fake
    at = new_app()
    at.chat_input[0].set_value("상태 확인 질문").run()
    return [(s.label, s.state) for s in at.status]
cached_answer = lambda q, model_id=None: {**fake_answer(q, model_id), "collected": None, "cached": True}
refused_answer = lambda q, model_id=None: {"answer": "근거 없음", "sources": [], "collected": None, "cached": False, "removed": 0}
states = {
    "수집": run_with(fake_answer),
    "캐시": run_with(cached_answer),
    "거절": run_with(refused_answer),
    "실패": run_with(failing_answer),
}
expected = {
    "수집": [("🔎 Hugging Face에서 모델 1개를 새로 수집·저장하고 답했어요", "complete")],
    "캐시": [("⚡ 비슷한 이전 질문의 답변을 가져왔어요", "complete")],
    "거절": [("근거 문서를 찾지 못했어요", "complete")],
    "실패": [("답변 중 오류가 났습니다", "error")],
}
check("20 진행 상태 4경로", states == expected, f"{states}")

# 21~25. 두 모델 비교 모드. compare_models를 가짜로 바꾼다
MODE_COMPARE = "🆚 모델 비교"
compare_calls = []
real_compare = generator.compare_models


def fake_compare(a: str, b: str) -> dict:
    compare_calls.append((a, b))
    pair = sorted([a, b])
    return {"answer": f"| 항목 | {pair[0]} | {pair[1]} |\n|---|---|---|\n| 라이선스 | apache-2.0 [1] | 확인되지 않음 |",
            "cached": False, "removed": 1, "collected": None,
            "sources": [{"nos": [1], "title": pair[0], "url": f"{config.HF_BASE_URL}{pair[0]}", "model_id": pair[0],
                         "kinds": ["모델 메타데이터"]}]}


def failing_compare(a: str, b: str) -> dict:
    compare_calls.append((a, b))
    raise RuntimeError("주입된 비교 실패")


def compare_app(fake) -> AppTest:
    generator.compare_models = fake
    compare_calls.clear()
    at = new_app()
    at.session_state["pending_question"] = "남아 있던 예시"
    at.button_group(key="mode").set_value(MODE_COMPARE).run()
    return at


generator.answer = fake_answer
at = compare_app(fake_compare)
compare_button = [b for b in at.button if "비교하기" in b.label]
check("21 비교 모드: 채팅 입력·예시 없음, 남은 예시 질문은 버리고 answer 호출 없음",
      len(at.chat_input) == 0 and not examples(at) and not calls and "pending_question" not in at.session_state
      and len(compare_button) == 1 and not at.exception, f"채팅 {len(at.chat_input)}, 호출 {calls}")

at.selectbox(key="compare_b").select(at.selectbox(key="compare_a").value).run()
check("22 같은 모델 두 개 → 비교하기 비활성", [b for b in at.button if "비교하기" in b.label][0].disabled)

at.selectbox(key="compare_a").select(MODEL_B).run()
at.selectbox(key="compare_b").select(MODEL_A).run()
[b for b in at.button if "비교하기" in b.label][0].click().run()
table = [m.value for m in at.markdown if m.value.startswith("| 항목 |")]
notice = any("원문 라이선스를 확인하세요" in c.value for c in at.caption)
check("23 비교 → 표·출처·라이선스 안내·배지(문장·칸), 열은 이름순",
      compare_calls == [(MODEL_B, MODEL_A)] and table and table[0].startswith(f"| 항목 | {MODEL_A} | {MODEL_B} |")
      and any("출처" in e.label for e in at.expander) and notice
      and any("근거 미확인 문장·칸 1개 제외" in m.value for m in at.markdown)
      and [(s.label, s.state) for s in at.status] == [("비교 완료", "complete")], f"{compare_calls}, {table[:1]}")

at.selectbox(key="compare_a").select(MODEL_A).run()
at.selectbox(key="compare_b").select(MODEL_B).run()
same_pair = any(m.value.startswith("| 항목 |") for m in at.markdown)
at.selectbox(key="compare_b").select([o for o in at.selectbox(key="compare_b").options if o not in (MODEL_A, MODEL_B)][0]).run()
other_pair = any(m.value.startswith("| 항목 |") for m in at.markdown)
check("24 결과는 같은 쌍(순서 무관)일 때만 표시, 다시 호출 없음", same_pair and not other_pair and len(compare_calls) == 1)

at = compare_app(failing_compare)
at.selectbox(key="compare_b").select(MODEL_A).run()
[b for b in at.button if "비교하기" in b.label][0].click().run()
errors = [e.value for e in at.error]
check("25 비교 실패 → 오류 상태·고정 문구·내부 내용 없음",
      [(s.label, s.state) for s in at.status] == [("비교 중 오류가 났습니다", "error")]
      and errors == ["비교 중 오류가 났습니다. 잠시 후 다시 시도해 주세요."] and not at.exception, f"{errors}")
generator.compare_models = real_compare

# 26~29. 조건으로 찾기 모드. find_models를 가짜로 바꾼다
import huggingfacerag.rag.explore as explore
MODE_EXPLORE = "🔎 조건으로 찾기"
real_find = explore.find_models
explore_calls = []


def fake_find(status: str):
    def find(condition: str) -> dict:
        explore_calls.append(condition)
        models = [{"model_id": MODEL_B, "title": MODEL_B, "url": f"{config.HF_BASE_URL}{MODEL_B}",
                   "reason": "라이선스: apache-2.0 [1]", "kinds": ["모델 메타데이터"]}] if status == "ok" else []
        return {"condition": condition, "status": status, "conditions": [], "described": ["라이선스가 apache-2.0이다"],
                "unsupported": ["가벼운"] if status == "unsupported" else [], "matched": 1 if status == "ok" else 30,
                "unknown": 0, "stale": 0, "not_selected": 0, "models": models}
    return find


def explore_app(find) -> AppTest:
    explore.find_models = find
    explore_calls.clear()
    at = new_app()
    at.session_state["pending_question"] = "남아 있던 예시"
    at.button_group(key="mode").set_value(MODE_EXPLORE).run()
    return at


def search(at: AppTest, condition: str) -> AppTest:
    at.text_input(key="explore_condition").set_value(condition)
    return at.button(key=[b.key for b in at.button if "찾기" in b.label and "explore_example" not in (b.key or "")][0]).click().run()


at = explore_app(fake_find("ok"))
check("26 탐색 모드: 채팅 입력 없음·예시 3개·남은 예시 질문 버림·answer 호출 없음",
      len(at.chat_input) == 0 and len([b for b in at.button if (b.key or "").startswith("explore_example_")]) == 3
      and "pending_question" not in at.session_state and not calls and not at.exception)

at = search(at, "apache-2.0 라이선스 모델")
understood = any("이렇게 이해했어요" in c.value for c in at.caption)
card = any(MODEL_B in m.value for m in at.markdown) and any("라이선스: apache-2.0 [1]" in c.value for c in at.caption)
source = any("모델 메타데이터" in m.value and config.HF_BASE_URL in m.value for m in at.markdown)
check("27 찾기 → 해석 표시·카드(이유·출처)·완료 상태", explore_calls == ["apache-2.0 라이선스 모델"] and understood and card and source
      and [(s.label, s.state) for s in at.status] == [("조건에 맞는 모델을 찾았어요", "complete")], f"{explore_calls}")

at.button(key="explore_ask_0").click().run()
check("28 카드의 '이 모델에 질문하기' → 질의응답 모드·그 모델 선택·채팅 입력",
      at.session_state["mode"] == "💬 질의응답" and at.session_state["selected_model"] == MODEL_B and len(at.chat_input) == 1)

shown = {}
for status, expect in [("unsupported", "확인할 수 없는 조건"), ("too_many", "조건을 더 좁혀"), ("none", "저장 모델이 없어요"),
                       ("unverified", "확인하지 못했어요"), ("failed", "해석하지 못했어요")]:
    at = search(explore_app(fake_find(status)), "조건")
    texts = [e.value for e in at.warning] + [e.value for e in at.info] + [e.value for e in at.error]
    shown[status] = any(expect in t for t in texts) and not any(MODEL_B in m.value for m in at.markdown)
check("29 상태별 안내 문구·카드 없음", all(shown.values()), f"{shown}")

# 29b. none인데 갱신 미완료로 뺀 모델만 있으면(정보 없음 0) "없다"고 단정하지 않음 (Codex 회차 4)
def stale_none(condition: str) -> dict:
    return {**fake_find("none")(condition), "unknown": 0, "stale": 2}
at = search(explore_app(stale_none), "조건")
infos = [e.value for e in at.info]
check("29b none + 갱신 미완료만 → 단정하지 않는 문구", any("단정할 수는 없어요" in t and "2개" in t for t in infos), f"{infos}")

# 30. 성공 뒤 새 조건이 실패하면 이전 카드가 남지 않음, 예외 내용은 화면에 없음
at = search(explore_app(fake_find("ok")), "첫 조건")
explore.find_models = lambda condition: (_ for _ in ()).throw(RuntimeError("주입된 탐색 실패"))
at = search(at, "두 번째 조건")
check("30 새 요청 실패 → 이전 카드 없음·오류 상태·고정 문구",
      not any(MODEL_B in m.value for m in at.markdown) and [(s.label, s.state) for s in at.status] == [("찾는 중 오류가 났습니다", "error")]
      and [e.value for e in at.error] == ["찾는 중 오류가 났습니다. 잠시 후 다시 시도해 주세요."])
explore.find_models = real_find

generator.answer, collector.indexed_model_ids = real_answer, real_ids
print(f"\n결과: {sum(results)}/{len(results)} PASS")
sys.exit(0 if all(results) else 1)   # 하나라도 실패하면 종료 코드 1
