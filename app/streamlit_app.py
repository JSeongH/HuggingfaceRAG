import streamlit as st
from huggingfacerag.rag.generator import answer



def render_message(message: dict) -> None:
    """ 대화 하나(user 또는 assistant)를 말풍선으로 그린다. """
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        for source in message.get("sources", []):
            nos = "".join(f"[{n}]" for n in source["nos"])
            st.markdown(f"{nos} [{source['title']}]({source['url']})")


st.title("오픈소스 AI 모델 검색기")
if "messages" not in st.session_state:
    st.session_state.messages = []

for message in st.session_state.messages:
    render_message(message)

if question := st.chat_input("Hugging Face 모델에 대해 물어보세요."):
    user_message = {"role": "user", "content": question}
    render_message(user_message)

    try:
        with st.spinner("문서를 찾아 답변하는 중..."):
            result = answer(question)
    except Exception as e:
        st.error(f"답변 중 오류가 났습니다 ({type(e).__name__}). 잠시 후 다시 질문해 주세요.")
        st.stop()

    bot_message = {
        "role": "assistant",
        "content": result["answer"],
        "sources": result["sources"],
    }
    render_message(bot_message)
    # 성공했을 때만 질문과 답을 함께 저장 → 답 없는 질문이 기록에 남지 않음
    st.session_state.messages.append(user_message)
    st.session_state.messages.append(bot_message)