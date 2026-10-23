import re

from huggingfacerag.ingest.collector import collect_models, indexed_model_ids
from huggingfacerag.llm import get_chat_model
from huggingfacerag.rag import cache
from huggingfacerag.rag.verify import remove_sentences, verify
from huggingfacerag.search.external import extract_model_keywords, matches_model, search_hub_models, starts_with_model
from huggingfacerag.search.retriever import retrieve



SYSTEM_PROMPT = """
[role]
너는 Hugging Face 모델에 대해 답하는 도우미야.

[rules]
1. 반드시 아래 [문서]에 있는 내용으로만 답하고 너의 사전 지식을 쓰면 안돼.
2. 문장마다 근거 문서 번호를 붙여줘. 근거가 여러 개면 [1][2]처럼 번호마다 대괄호를 따로 써줘.
3. 질문의 일부가 문서에 없으면, 그 부분은 "제공된 문서에 없습니다."라고 답해줘. 문서에 없다는 문장에는 번호를 붙이지 마.
4. 한국어로 답변해줘.
5. 숫자와 단위는 문서에 적힌 그대로 써줘. (예: 117B를 1170억으로 바꾸지 마)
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
            # model_id는 캐시 무효화(6-2)에 쓴다. UI는 nos·title·url만 쓴다
            grouped[url] = {"nos": [], "title": meta["title"], "url": url, "model_id": meta["model_id"]}
        grouped[url]["nos"].append(i)
    return list(grouped.values())


def matched_model_ids(keyword: str) -> list[str]:
    """ 저장된 모델 중 질문한 모델과 이름이 맞는 것.
        이름이 keyword로 시작하는 모델(보통 공식 모델)을 우선하고, 없을 때만 중간 일치를 쓴다.
        Llama-3은 시작 일치가 없어 중간 일치(Meta-Llama-3-8B)를 쓴다. """
    matched = [m for m in indexed_model_ids() if matches_model(m, keyword)]
    prefix = [m for m in matched if starts_with_model(m, keyword)]
    return prefix or matched


def scope_model_ids(keywords: list[str]) -> list[str] | None:
    """ 검색 범위로 쓸 저장된 모델 id들. 모델 이름이 없는 질문은 None(범위 제한 없음). """
    if not keywords:
        return None
    # 검색어끼리 같은 모델을 가리키면 중복 제거
    return list(dict.fromkeys(m for keyword in keywords for m in matched_model_ids(keyword)))


def refuse(collected: dict | None) -> dict:
    return {"answer": NO_EVIDENCE_ANSWER, "sources": [], "collected": collected, "cached": False, "removed": 0}


def answer(question: str) -> dict:
    keywords = extract_model_keywords(question)
    model_ids = scope_model_ids(keywords)
    missing = [keyword for keyword in keywords if not matched_model_ids(keyword)]
    collected = None      # 외부 수집을 했다면 그 결과 (UI·실험에서 확인용)

    # 1. 답변 캐시: 질문한 모델 집합이 같고 질문이 충분히 비슷하면 LLM 없이 바로 답한다 (5단계)
    #    질문한 모델 중 아직 저장 안 된 게 있으면 건너뜀: 일부 모델만으로 만든 집합이 다른 캐시와 맞을 수 있음
    cached = None if missing else cache.lookup(question, model_ids)
    if cached:
        return cached

    # 2. 처음 보는 모델 → 외부에서 수집 후 범위를 다시 계산 (처음 한 번만 느림)
    for keyword in missing:
        collected = collect_models(search_hub_models(keyword))
    if missing:
        model_ids = scope_model_ids(keywords)
    if model_ids == []:
        return refuse(collected)

    # 3. 근거 검색 → 답변 생성 → 인용 확인
    hits = retrieve(question, model_ids=model_ids)
    if not hits:
        return refuse(collected)

    user_prompt = f"[문서]\n{build_context(hits)}\n\n[질문]\n{question}"
    response = get_chat_model().invoke([
        ("system", SYSTEM_PROMPT),
        ("human", user_prompt),
    ])

    # 4. 근거 검증(6단계): 근거를 확인하지 못한 문장은 빼고 보여 준다. 남은 인용이 없으면 거절
    text = response.content
    issues = verify(text, hits)
    if issues:
        text = remove_sentences(text, issues)
    sources = cited_sources(text, hits)
    if not sources:
        return refuse(collected)

    result = {"answer": text, "sources": sources, "collected": collected, "cached": False, "removed": len(issues)}
    cache.save(question, model_ids, result)
    return result