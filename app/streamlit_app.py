import time

import streamlit as st

from huggingfacerag.errors import MissingKeyError

st.set_page_config(page_title="오픈소스 AI 모델 검색기", page_icon="🤗", layout="centered")   # 첫 명령, 여기 한 곳에서만

try:
    from huggingfacerag import config
    from huggingfacerag.ingest.collector import indexed_model_ids
    from huggingfacerag.rag.explore import FIELD_LABELS, find_models
    from huggingfacerag.rag.generator import answer, compare_models
    from huggingfacerag.store.vectordb import get_cache_collection, get_collection
except MissingKeyError:
    # config.py가 LLM_API_KEY가 없으면 멈춘다(fail-fast). 트레이스백 대신 할 일만 안내한다
    st.error("⚙️ LLM_API_KEY가 설정되지 않았습니다.")
    st.markdown("프로젝트 루트의 `.env`에 `LLM_API_KEY=...`를 넣고 앱을 다시 실행하세요. (`.env.example` 참고)")
    st.stop()
except Exception:
    # 그 밖의 초기화 실패는 내용(내부 경로·메시지)을 화면에 보이지 않는다
    st.error("⚙️ 앱을 초기화하지 못했습니다. 터미널에서 `uv run python scripts/check_setup.py`로 설정을 확인하세요.")
    st.stop()


# 처음 화면의 예시 질문 (화면 문구라 config가 아니라 여기에 둔다 — 프롬프트를 generator.py에 둔 것과 같은 이유)
EXAMPLE_QUESTIONS = [
    "gpt-oss-20b와 gpt-oss-120b의 차이를 알려줘.",
    "whisper-large-v3는 몇 개의 언어를 지원해?",
    "Llama 3의 라이선스는 뭐야?",
    "Qwen2.5-7B는 어떤 언어를 지원해?",
]
# 모델을 골랐을 때의 예시 ({name} = 조직을 뺀 모델 이름)
MODEL_EXAMPLES = [
    "{name}의 라이선스는 뭐야?",
    "{name}는 어떤 작업에 쓰는 모델이야?",
    "{name}는 어떤 언어를 지원해?",
]
# 모델을 고르지 않은 대화(질문에서 모델 이름을 찾는 모드)의 대화 키
ALL_MODELS_KEY = "__all__"
# 본문 모드. 비교는 대화가 아니라 표 한 건이라 질의응답과 화면을 나눈다
MODE_QA, MODE_COMPARE, MODE_EXPLORE = "💬 질의응답", "🆚 모델 비교", "🔎 조건으로 찾기"
EXPLORE_EXAMPLES = [
    "MIT 라이선스인 음성 인식 모델",
    "한국어와 영어를 모두 지원하는 모델",
    "MIT 라이선스가 아닌 음성 인식 모델",   # 예시는 결과가 EXPLORE_CANDIDATES(20) 이하인 조건으로 (explore_check: 1·8·11개)
]
# 조건 탐색 상태별 안내 (rag/explore.find_models의 status)
EXPLORE_STATUS_LABELS = {
    "ok": "조건에 맞는 모델을 찾았어요",
    "none": "조건에 맞는 저장 모델이 없어요",
    "unverified": "후보를 확인하지 못했어요",
    "unsupported": "확인할 수 없는 조건이 있어요",
    "too_many": "조건에 맞는 모델이 너무 많아요",
    "failed": "조건을 해석하지 못했어요",
}
LICENSE_NOTICE = ("⚖️ 라이선스는 모델 카드에 적힌 표기를 옮긴 것입니다. "
                  "실제로 쓰기 전에 Hugging Face의 원문 라이선스를 확인하세요.")


def knowledge_stats() -> dict:
    """ 사이드바 숫자. 측정 결과 8ms라 따로 기억(cache)하지 않고 매번 센다 """
    return {
        "models": len(indexed_model_ids()),
        "chunks": get_collection().count(),
        "cache": get_cache_collection().count(),
    }


def submit_example(question: str) -> None:
    """ 예시 버튼 콜백. 다음 실행에서 본문이 한 번만 꺼내 쓴다 """
    st.session_state.pending_question = question


def chat_key() -> str:
    """ 지금 보고 있는 대화의 키. 모델별로 대화 기록을 따로 둔다 """
    return st.session_state.get("selected_model") or ALL_MODELS_KEY


def current_chat() -> list[dict]:
    return st.session_state.chats.setdefault(chat_key(), [])


def clear_chat() -> None:
    """ 지금 보고 있는 대화만 지운다. 다른 모델의 대화는 그대로 """
    st.session_state.chats[chat_key()] = []
    st.session_state.pop("pending_question", None)


def render_badges(message: dict) -> None:
    """ 이 답이 어떻게 만들어졌는지 한 줄로 (요구사항 1·2가 보이게) """
    if message.get("cached"):
        st.badge("⚡ 이전 답변 재사용", color="green")
    collected = message.get("collected")
    if collected and collected["added"]:
        st.badge(f"🔎 외부에서 모델 {len(collected['added'])}개 수집·저장", color="orange")
    if message.get("removed"):
        # 문장은 빼고, 표의 칸은 "확인되지 않음"으로 바꾼다 (6단계)
        st.badge(f"🔍 근거 미확인 문장·칸 {message['removed']}개 제외", color="gray")
    if message.get("elapsed") is not None:
        st.badge(f"⏱ {message['elapsed']:.1f}초", color="blue")


def render_sources(sources: list[dict]) -> None:
    with st.expander(f"📚 출처 {len(sources)}개", expanded=True):
        for source in sources:
            nos = "".join(f"[{n}]" for n in source["nos"])
            # 출처 유형: 모델 메타데이터(card_data 요약) / 모델 카드(본문)
            kinds = " · " + "·".join(source["kinds"]) if source.get("kinds") else ""
            st.markdown(f"**{nos}** [{source['title']}]({source['url']}){kinds}")


def render_message(message: dict) -> None:
    """ 대화 하나(user 또는 assistant)를 말풍선으로 그린다. """
    avatar = "🙋" if message["role"] == "user" else "🤗"
    with st.chat_message(message["role"], avatar=avatar):
        st.markdown(message["content"])
        if message["role"] != "assistant":
            return
        if message.get("sources"):
            render_sources(message["sources"])
        else:
            # 거절: 근거가 없으면 답하지 않는다 (요구사항 2)
            st.caption("💡 모델 이름을 정확히 넣어 다시 물어보세요. 처음 보는 모델이면 Hugging Face에서 찾아 저장합니다.")
        render_badges(message)
        collected = message.get("collected")
        if collected and collected["added"]:
            # 새로 수집한 모델 전체 목록 (검색어 하나당 최대 EXTERNAL_SEARCH_LIMIT + EXTERNAL_FAMILY_LIMIT개)
            with st.expander(f"🔎 새로 수집한 모델 {len(collected['added'])}개"):
                st.markdown("\n".join(f"- [{m}]({config.HF_BASE_URL}{m})" for m in collected["added"]))


def status_label(result: dict) -> str:
    """ 처리가 끝난 뒤 진행 상태 상자에 남길 문구 """
    collected = result.get("collected")
    if collected and collected["added"]:
        return f"🔎 Hugging Face에서 모델 {len(collected['added'])}개를 새로 수집·저장하고 답했어요"
    if result.get("cached"):
        return "⚡ 비슷한 이전 질문의 답변을 가져왔어요"
    if not result.get("sources"):
        return "근거 문서를 찾지 못했어요"
    return "답변 완료"


def ask(question: str, model_id: str | None) -> None:
    # 답을 저장할 대화는 질문을 처리하기 시작할 때 정한다
    chat = st.session_state.chats.setdefault(model_id or ALL_MODELS_KEY, [])
    user_message = {"role": "user", "content": question}
    render_message(user_message)
    # 진행 상태: 처리 중에는 안내, 끝나면 결과에 맞는 문구로 바꾼다
    result, failure = None, None
    with st.status("답변을 준비하는 중… (처음 보는 모델이면 Hugging Face에서 수집하느라 1분 정도 걸릴 수 있어요)",
                   expanded=False) as status:
        try:
            start = time.perf_counter()
            result = answer(question, model_id=model_id)
            elapsed = time.perf_counter() - start
            status.update(label=status_label(result), state="complete")
        except Exception as e:
            # 예외를 블록 밖으로 던지지 않아야 오류 상태가 최종으로 남는다
            failure = e
            status.update(label="답변 중 오류가 났습니다", state="error")
    if failure is not None:
        # 예외 종류·내용은 화면에 보이지 않는다
        st.error("답변 중 오류가 났습니다. 잠시 후 다시 질문해 주세요.")
        return   # st.stop() 대신: 아래 사이드바는 계속 그린다. 실패한 질문은 기록에 남기지 않음

    bot_message = {
        "role": "assistant",
        "content": result["answer"],
        "sources": result["sources"],
        "collected": result["collected"],
        "cached": result["cached"],
        "removed": result["removed"],
        "elapsed": elapsed,
    }
    render_message(bot_message)
    # 성공했을 때만 질문과 답을 함께 저장 → 답 없는 질문이 기록에 남지 않음
    chat.append(user_message)
    chat.append(bot_message)


def start_chat(model_id: str) -> None:
    """ 탐색 카드 버튼 콜백: 그 모델을 고르고 질의응답으로 → 그 모델의 대화로 이어진다 """
    st.session_state.selected_model = model_id
    st.session_state.mode = MODE_QA


def submit_explore_example(condition: str) -> None:
    st.session_state.explore_condition = condition
    st.session_state.explore_pending = True


def render_explore_result(result: dict) -> None:
    status = result["status"]
    if result["described"]:
        st.caption("이렇게 이해했어요: " + " · ".join(result["described"]))
    if result["stale"]:
        st.caption(f"갱신이 끝나지 않은 모델 {result['stale']}개는 제외했어요.")
    if status == "ok":
        st.success(f"{len(result['models'])}개 모델 (조건에 맞는 저장 모델 {result['matched']}개)")
        cols = st.columns(2)
        for i, model in enumerate(result["models"]):
            with cols[i % 2].container(border=True):
                st.markdown(f"**{model['model_id']}**")
                st.caption(model["reason"])
                # 근거: 그 모델의 항목 메타데이터 문서 (제목·원문 출처)
                st.markdown(f"**[1]** [{model['title']}]({model['url']}) · {'·'.join(model['kinds'])}")
                st.button("💬 이 모델에 질문하기", key=f"explore_ask_{i}", on_click=start_chat, args=(model["model_id"],),
                          use_container_width=True)
    elif status == "none":
        # 정보가 없는 모델·갱신 미완료로 뺀 모델이 있으면 "없다"고 단정하지 않는다
        unchecked = result["unknown"] + result["stale"]
        if unchecked:
            st.info(f"확인한 모델 중에는 조건에 맞는 저장 모델이 없어요. 다만 조건에 쓴 정보가 없거나 갱신이 끝나지 않은 모델 "
                    f"{unchecked}개는 확인하지 못해 없다고 단정할 수는 없어요.")
        else:
            st.info("조건에 맞는 저장 모델이 없어요. 질의응답에서 모델 이름으로 물으면 Hugging Face에서 찾아 저장합니다.")
    elif status == "unsupported":
        st.warning("메타데이터로 확인할 수 없는 조건이 있어 결과를 보여 드리지 않아요: " + " · ".join(result["unsupported"]))
        st.caption("찾을 수 있는 조건: " + " · ".join(FIELD_LABELS.values()))
    elif status == "too_many":
        st.info(f"조건에 맞는 모델이 {result['matched']}개로 많아요({config.EXPLORE_CANDIDATES}개까지 보여 드려요). 조건을 더 좁혀 주세요.")
    elif status == "unverified":
        st.warning("후보는 있지만 확인하지 못했어요. 잠시 후 다시 시도해 주세요. (없다는 뜻이 아니에요)")
    else:
        st.error("조건을 해석하지 못했어요. 표현을 바꿔 다시 시도해 주세요.")


def render_explore() -> None:
    """ 조건 기반 모델 탐색. 저장된 모델 중에서 메타데이터로 확인할 수 있는 조건만 찾는다 """
    st.caption("저장된 모델 중에서 라이선스·작업 종류·라이브러리·지원 언어·기반 모델 조건으로 찾아요.")
    cols = st.columns(len(EXPLORE_EXAMPLES))
    for i, example in enumerate(EXPLORE_EXAMPLES):
        cols[i].button(example, key=f"explore_example_{i}", on_click=submit_explore_example, args=(example,),
                       use_container_width=True)
    with st.form("explore_form"):
        condition = st.text_input("찾는 조건", key="explore_condition", placeholder="예: MIT 라이선스인 음성 인식 모델")
        submitted = st.form_submit_button("🔎 찾기", type="primary")
    if (submitted or st.session_state.pop("explore_pending", False)) and condition.strip():
        st.session_state.pop("explore_result", None)   # 새 요청: 실패해도 이전 조건의 결과가 남지 않게
        with st.status("조건을 해석하고 저장된 모델에서 찾는 중…", expanded=False) as status:
            try:
                result = find_models(condition.strip())
                status.update(label=EXPLORE_STATUS_LABELS[result["status"]],
                              state="error" if result["status"] == "failed" else "complete")
                st.session_state.explore_result = result
            except Exception:
                status.update(label="찾는 중 오류가 났습니다", state="error")
                st.error("찾는 중 오류가 났습니다. 잠시 후 다시 시도해 주세요.")   # 예외 내용은 보이지 않는다
                return
    saved = st.session_state.get("explore_result")
    if saved and saved["condition"] == condition.strip():
        render_explore_result(saved)


def render_compare(model_options: list[str]) -> None:
    """ 두 모델 비교표. 결과는 마지막 1건만 보관하고, 지금 고른 쌍의 결과일 때만 보여 준다 """
    if len(model_options) < 2:
        st.info("비교하려면 저장된 모델이 2개 이상 있어야 합니다.")
        return
    col_a, col_b = st.columns(2)
    model_a = col_a.selectbox("모델 A", model_options, index=0, key="compare_a")
    model_b = col_b.selectbox("모델 B", model_options, index=1, key="compare_b")
    pair = sorted([model_a, model_b])
    st.caption("표의 열은 모델 이름순으로 정렬해 보여 줍니다. (A·B 순서를 바꿔도 같은 결과)")
    if st.button("🆚 비교하기", type="primary", disabled=model_a == model_b,
                 help="서로 다른 두 모델을 고르세요." if model_a == model_b else None):
        with st.status("두 모델의 카드에서 근거를 모아 비교표를 만드는 중…", expanded=False) as status:
            try:
                start = time.perf_counter()
                result = compare_models(model_a, model_b)
                elapsed = time.perf_counter() - start
                label = ("⚡ 이전 비교 결과를 가져왔어요" if result["cached"]
                         else "비교 완료" if result["sources"] else "비교할 근거를 찾지 못했어요")
                status.update(label=label, state="complete")
                st.session_state.compare_result = {"pair": pair, "result": {**result, "elapsed": elapsed}}
            except Exception:
                status.update(label="비교 중 오류가 났습니다", state="error")
                st.error("비교 중 오류가 났습니다. 잠시 후 다시 시도해 주세요.")   # 예외 내용은 보이지 않는다
                return

    saved = st.session_state.get("compare_result")
    if not saved or saved["pair"] != pair:
        return
    result = saved["result"]
    with st.container(border=True):
        st.markdown(result["answer"])
        if result["sources"]:
            render_sources(result["sources"])
            st.caption(LICENSE_NOTICE)
        else:
            # 근거가 없거나 표 머리행(열 = 모델)을 확인하지 못하면 보여 주지 않는다 (요구사항 2)
            st.caption("💡 두 모델 중 메타데이터가 없는 모델이 있거나 표를 검증하지 못했어요. 다른 모델로 시도해 보세요.")
        render_badges(result)


st.session_state.setdefault("chats", {})   # {대화 키: [메시지…]}

# ---------- 사이드바 위쪽: 질문할 모델 선택 (본문보다 먼저 그려야 고른 값이 이번 실행에 반영된다) ----------
with st.sidebar:
    try:
        model_options = [None] + sorted(indexed_model_ids())
    except Exception:
        model_options = [None]   # 목록을 못 불러와도 "전체에서 찾기"로 채팅은 계속
        st.caption("⚠️ 모델 목록을 불러오지 못했어요.")
    if st.session_state.get("selected_model") not in model_options:
        st.session_state.selected_model = None
    st.selectbox(
        "질문할 모델",
        model_options,
        key="selected_model",
        format_func=lambda m: "🔍 전체에서 찾기" if m is None else m,
        help="모델을 고르면 질문에 모델 이름이 없어도 그 모델의 카드로 답하고, 대화 기록도 모델별로 따로 남습니다.",
    )
    selected = st.session_state.selected_model
    if selected:
        st.caption(f"[Hugging Face에서 보기]({config.HF_BASE_URL}{selected})")

# ---------- 본문 ----------
st.title("🤗 오픈소스 AI 모델 검색기")
st.caption("Hugging Face 모델의 라이선스·지원 언어·용도·차이를 물어보세요. 답변마다 근거 문서를 함께 보여 드립니다.")
# 처음 값은 default가 아니라 세션 상태로: 탐색 카드 버튼(start_chat)이 mode를 바꾸므로 둘을 함께 쓰면 Streamlit이 경고한다
st.session_state.setdefault("mode", MODE_QA)
mode = st.segmented_control("모드", [MODE_QA, MODE_COMPARE, MODE_EXPLORE], required=True, key="mode",
                            label_visibility="collapsed")

# 색인 0건 안내. 모델 이름이 있는 질문은 외부 수집으로 답할 수 있어 채팅은 막지 않는다
try:
    index_empty = get_collection().count() == 0
except Exception:
    index_empty = False   # 조회 실패는 사이드바 지식 현황에서 안내한다
if index_empty:
    st.warning("저장된 근거 문서가 없습니다. 아래 명령으로 먼저 수집·색인하세요. "
               "(모델 이름을 넣어 질문하면 Hugging Face에서 찾아 저장할 수도 있어요)")
    st.code("uv run python scripts/collect.py\nuv run python scripts/index_raw.py", language="bash")

# 직접 입력과 예시 버튼을 한 경로로: 예시는 pop으로 한 번만 쓰여 rerun·오류 뒤 다시 보내지 않는다
# 예시를 먼저 꺼내 둔다 → 직접 입력이 함께 들어와도 예시가 남아 다음에 다시 보내지지 않음. 직접 입력이 우선
# 비교·탐색 모드로 바꾸면 남은 예시 질문은 버린다 (모드를 바꾼 뒤 질문이 늦게 나가는 혼동 방지)
pending = st.session_state.pop("pending_question", None)

if mode == MODE_COMPARE:
    # 비교·탐색 모드에는 채팅 입력을 그리지 않는다 (입력이 질의응답 대화로 들어가는 혼동 방지)
    render_compare([m for m in model_options if m is not None])
elif mode == MODE_EXPLORE:
    render_explore()
else:
    st.markdown(f"**지금 대화:** `{selected}`" if selected else "**지금 대화:** 전체 (질문에서 모델 이름을 찾아 답해요)")
    question = st.chat_input("Hugging Face 모델에 대해 물어보세요.") or pending

    if not current_chat() and not question:
        st.markdown("##### 이런 걸 물어볼 수 있어요")
        examples = ([q.format(name=selected.split("/")[-1]) for q in MODEL_EXAMPLES] if selected else EXAMPLE_QUESTIONS)
        cols = st.columns(2)
        for i, example in enumerate(examples):
            cols[i % 2].button(example, key=f"example_{i}", on_click=submit_example, args=(example,), use_container_width=True)

    for message in current_chat():
        render_message(message)

    if question:
        ask(question, selected)

# ---------- 사이드바 (답변 처리 뒤에 그려 방금 저장한 것까지 반영) ----------
with st.sidebar:
    st.divider()
    st.header("🤗 이 챗봇은")
    st.markdown(
        "Hugging Face **모델 카드**를 근거로 답합니다.\n\n"
        "1. 저장된 문서에서 근거를 찾고\n"
        "2. 처음 보는 모델이면 Hugging Face에서 **수집·저장**하고\n"
        "3. 비슷한 질문은 **이전 답변**으로 바로 답합니다.\n\n"
        "모든 답변에는 **출처**가 붙고, 근거가 없으면 답하지 않습니다."
    )
    st.divider()
    try:
        stats = knowledge_stats()
        # 좁은 사이드바에 3칸이면 "1,734"가 잘려서(화면 캡처로 확인) 2칸 + 아래 1줄로
        col1, col2 = st.columns(2)
        col1.metric("모델", stats["models"])
        col2.metric("캐시", stats["cache"])
        st.metric("근거 조각", f"{stats['chunks']:,}")
    except Exception:
        st.caption("⚠️ 지식 현황을 불러오지 못했어요. 질문은 계속할 수 있어요.")
    st.caption(f"답변 {config.CHAT_MODEL} · 임베딩 {config.EMBEDDING_MODEL}")
    st.divider()
    st.button("🗑 대화 지우기", on_click=clear_chat, use_container_width=True)
