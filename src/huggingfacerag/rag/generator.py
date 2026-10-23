import re

from huggingfacerag.llm import get_chat_model
from huggingfacerag.search.retriever import retrieve



SYSTEM_PROMPT = """
[role]
너는 Hugging Face 모델에 대해 답하는 도우미야.

[rules]
1. 반드시 아래 [문서]에 있는 내용으로만 답하고 너의 사전 지식을 쓰면 안돼.
2. 문장마다 근거 문서 번호를 붙여줘. 근거가 여러 개면 [1][2]처럼 번호마다 대괄호를 따로 써줘.
3. 질문의 일부가 문서에 없으면, 그 부분은 "제공된 문서에 없습니다."라고 답해줘.
4. 한국어로 답변해줘.
"""

NO_EVIDENCE_ANSWER = "내부 문서에서 근거를 찾지 못해 답변할 수 없습니다."


def build_context(hits: list[dict]) -> str:
    """ 검색 결과를 [번호] 붙인 텍스트로 만든다. """
    blocks = []
    for i, hit in enumerate(hits, start=1):
        meta = hit["metadata"]
        blocks.append(f"[{i}] {meta['title']}\n{hit["text"]}")
    return "\n\n".join(blocks)


def cited_sources(text: str, hits: list[dict]) -> list[dict]:
    """ 답변이 인용한 번호의 출처만 남기고, 같은 URL은 번호를 모아 하나로 묶는다. """
    # [1], [1, 2], [1-3] 모두 받는다. 숫자·쉼표·공백·-만 있는 대괄호만 인용으로 본다
    cited = set()
    for inside in re.findall(r"\[([\d,\s-]+)\]", text):
        cited.update(int(n) for n in re.findall(r"\d+", inside))

    grouped = {}
    for i, hit in enumerate(hits, start=1):
        if i not in cited:
            continue
        meta = hit["metadata"]
        url = meta["source_url"]
        if url not in grouped:
            grouped[url] = {"nos": [], "title": meta["title"], "url": url}
        grouped[url]["nos"].append(i)
    return list(grouped.values())


def answer(question: str) -> dict:
    hits = retrieve(question)
    if not hits:
        return {"answer": NO_EVIDENCE_ANSWER, "sources": []}

    user_prompt = f"[문서]\n{build_context(hits)}\n\n[질문]\n{question}"
    response = get_chat_model().invoke([
        ("system", SYSTEM_PROMPT),
        ("human", user_prompt),
    ])

    text = response.content
    sources = cited_sources(text, hits)
    if not sources:
        return {"answer": NO_EVIDENCE_ANSWER, "sources": []}
    return {"answer": text, "sources": sources}