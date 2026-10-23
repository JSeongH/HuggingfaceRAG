import streamlit as st
from huggingfacerag.rag.generator import answer



def render_message(message: dict) -> None:
    """ 대화 하나(user 또는 assistant)를 말풍선으로 그린다. """
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        for source in message.get("sources", []):
            nos = "".join(f"[{n}]" for n in source["nos"])
            st.markdown(f"{nos} [{source['title']}]({source['url']})")
        if message.get("removed"):
            st.caption(f"🔍 근거를 확인하지 못한 문장 {message['removed']}개는 빼고 보여 드렸어요.")
        if message.get("cached"):
            st.caption("⚡ 비슷한 이전 질문의 답변을 바로 가져왔어요.")
        collected = message.get("collected")
        if collected and collected["added"]:
            # 요구사항 1이 보이게: 외부 검색 → 저장 → 다음엔 내부 문서로 답함
            st.caption(f"🔎 외부에서 모델 {len(collected['added'])}개를 새로 수집해 저장했어요. 다음 질문부터는 내부 문서로 바로 답해요.")


st.title("오픈소스 AI 모델 검색기")
if "messages" not in st.session_state:
    st.session_state.messages = []

for message in st.session_state.messages:
    render_message(message)

if question := st.chat_input("Hugging Face 모델에 대해 물어보세요."):
    user_message = {"role": "user", "content": question}
    render_message(user_message)

    try:
        with st.spinner("문서를 찾는 중... (처음 보는 모델이면 외부에서 수집하느라 1분 정도 걸릴 수 있어요)"):
            result = answer(question)
    except Exception as e:
        st.error(f"답변 중 오류가 났습니다 ({type(e).__name__}). 잠시 후 다시 질문해 주세요.")
        st.stop()

    bot_message = {
        "role": "assistant",
        "content": result["answer"],
        "sources": result["sources"],
        "collected": result["collected"],
        "cached": result["cached"],
        "removed": result["removed"],
    }
    render_message(bot_message)
    # 성공했을 때만 질문과 답을 함께 저장 → 답 없는 질문이 기록에 남지 않음
    st.session_state.messages.append(user_message)
    st.session_state.messages.append(bot_message)