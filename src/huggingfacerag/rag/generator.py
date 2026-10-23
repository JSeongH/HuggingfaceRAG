import re
from functools import lru_cache
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from huggingfacerag import config
from huggingfacerag.ingest.collector import collect_models, indexed_model_ids
from huggingfacerag.llm import get_chat_model
from huggingfacerag.rag import cache
from huggingfacerag.rag.verify import remove_sentences, verify, verify_table
from huggingfacerag.search.external import extract_model_keywords, matches_model, search_hub_models, starts_with_model
from huggingfacerag.search.retriever import retrieve
from huggingfacerag.store.vectordb import get_collection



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

# ---------- 도메인 특화 기능: 두 모델 비교표 ----------
# 비교 질문 문구는 캐시 키(질문)와 근거 검색어로 쓴다. 모델은 정렬된 순서로 넣어 (A,B)·(B,A)가 같은 캐시가 되게 한다
COMPARE_QUESTION = "{a}와 {b}의 라이선스, 작업 종류, 라이브러리, 기반 모델, 지원 언어, 크기(파라미터) 비교"
COMPARE_ROWS = ("라이선스", "작업 종류", "라이브러리", "기반 모델", "지원 언어", "크기(파라미터)")
COMPARE_PROMPT = """
[role]
너는 Hugging Face 모델 두 개를 비교하는 도우미야.

[rules]
1. 반드시 아래 [문서]에 있는 내용으로만 답하고 너의 사전 지식을 쓰면 안돼.
2. 마크다운 표를 정확히 하나 만들어줘. 머리행은 아래 그대로 쓰고, 행은 {rows} 순서로 써줘.
   | 항목 | {a} | {b} |
   |---|---|---|
3. 칸마다 그 열 모델의 근거 문서 번호를 [1]처럼 붙여줘. 다른 모델의 문서를 그 열의 근거로 쓰면 안돼.
4. 문서에 없는 칸에는 "문서에 없음"이라고만 쓰고 번호를 붙이지 마.
5. 표 아래에 두 모델의 가장 큰 차이를 한두 문장으로 쓰고, 문장마다 근거 번호를 붙여줘.
6. 숫자와 단위는 문서에 적힌 그대로 써줘. 한국어로 답변해줘.
"""

# 근거의 출처 유형 ("항목 메타데이터/외부 문서 구분"). 화면 문구라 프롬프트처럼 여기에 둔다
#   summary: card_data(라이선스·언어 등)로 만든 모델 메타데이터 조각 / body: Hugging Face에서 받은 모델 카드 본문
SOURCE_KIND = {"summary": "모델 메타데이터", "body": "모델 카드"}


def source_kind(meta: dict) -> str:
    return SOURCE_KIND.get(meta.get("chunk_type"), "모델 카드")


def build_context(hits: list[dict]) -> str:
    """ 검색 결과를 [번호] (출처 유형) 제목 형태로 만든다. """
    blocks = []
    for i, hit in enumerate(hits, start=1):
        meta = hit["metadata"]
        blocks.append(f"[{i}] ({source_kind(meta)}) {meta['title']}\n{hit["text"]}")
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
            # model_id는 캐시 무효화(6-2)에, kinds는 출처 유형 표시에 쓴다
            grouped[url] = {"nos": [], "title": meta["title"], "url": url, "model_id": meta["model_id"], "kinds": []}
        grouped[url]["nos"].append(i)
        kind = source_kind(meta)
        if kind not in grouped[url]["kinds"]:   # 같은 모델의 메타데이터·카드 본문을 함께 인용하면 둘 다
            grouped[url]["kinds"].append(kind)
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


def selected_summary(model_id: str) -> dict | None:
    """ 화면에서 고른 모델의 요약 조각(card_data 메타데이터). 없으면 None """
    got = get_collection().get(ids=[f"{model_id}::summary"], include=["documents", "metadatas"])
    if not got["ids"]:
        return None
    # distance는 검색 결과가 아니라서 없음. 거리 필터(retrieve) 뒤에 넣으므로 쓰이지 않는다
    return {"text": got["documents"][0], "metadata": got["metadatas"][0], "distance": None}


# ---------- RAG 파이프라인: LangGraph retrieve → generate ----------
# 노드 함수를 이 파일에 두는 이유: 따로 빼면 generator ↔ graph 순환 import가 되고,
# 실험 스크립트가 바꿔 끼우는 generator.retrieve·get_chat_model·cache.lookup이 노드에 적용되지 않는다

class RagState(TypedDict, total=False):
    question: str
    model_id: str | None         # 화면에서 고른 모델
    compare: list[str] | None    # 비교할 두 모델, 정렬된 순서. 있으면 비교 경로
    model_ids: list[str] | None  # 검색 범위. None = 범위 제한 없이 전체 검색
    collected: dict | None       # 외부 수집을 했다면 그 결과 (UI·실험에서 확인용)
    hits: list[dict]             # 생성에 넘길 근거
    result: dict                 # 채워지면 끝 (캐시 적중·거절·답변)


def retrieve_step(state: RagState) -> dict:
    """ retrieve 노드: 생성 전까지의 모든 단계.
        일찍 끝나면(캐시 적중·거절) {"result"}, 아니면 {"hits", "model_ids", "collected"}를 돌려준다. """
    if state.get("compare"):
        return retrieve_compare(state["question"], state["compare"])
    question, model_id = state["question"], state.get("model_id")
    summary = None
    if model_id:
        summary = selected_summary(model_id)
        if summary is None:
            return {"result": refuse(None)}   # 선택한 모델의 메타데이터 없이는 답하지 않음. 캐시 조회보다 먼저 확인
        keywords, model_ids, missing = [], [model_id], []
    else:
        keywords = extract_model_keywords(question)
        model_ids = scope_model_ids(keywords)
        missing = [keyword for keyword in keywords if not matched_model_ids(keyword)]
    collected = None

    # 1. 답변 캐시: 질문한 모델 집합이 같고 질문이 충분히 비슷하면 LLM 없이 바로 답한다 (5단계)
    #    질문한 모델 중 아직 저장 안 된 게 있으면 건너뜀: 일부 모델만으로 만든 집합이 다른 캐시와 맞을 수 있음
    cached = None if missing else cache.lookup(question, model_ids)
    if cached:
        return {"result": cached}

    # 2. 처음 보는 모델 → 외부에서 수집 후 범위를 다시 계산 (처음 한 번만 느림)
    for keyword in missing:
        collected = collect_models(search_hub_models(keyword))
    if missing:
        model_ids = scope_model_ids(keywords)
    if model_ids == []:
        return {"result": refuse(collected)}

    # 3. 근거 검색
    hits = retrieve(question, model_ids=model_ids)
    if summary:
        # 선택한 모델의 요약을 근거 맨 앞에 항상 넣는다. 검색 결과의 같은 요약은 빼서 중복 없이 TOP_K개
        rest = [h for h in hits
                if h["metadata"].get("chunk_type") != "summary" or h["metadata"]["model_id"] != model_id]
        hits = [summary] + rest[: config.TOP_K - 1]
    if not hits:
        return {"result": refuse(collected)}
    return {"hits": hits, "model_ids": model_ids, "collected": collected}


def retrieve_compare(question: str, pair: list[str]) -> dict:
    """ 비교 경로의 retrieve. 모델마다 따로 모아 근거가 한쪽으로 쏠리지 않게 한다.
        모델마다 요약 조각 1 + 그 모델 범위 검색 TOP_K-1 (질의응답에서 모델 하나에 쓰는 근거 수와 같음) """
    summaries = [selected_summary(m) for m in pair]
    if None in summaries:
        return {"result": refuse(None)}   # 한쪽이라도 메타데이터가 없으면 비교하지 않음. 캐시 조회보다 먼저 확인
    cached = cache.lookup(question, pair, mode="compare")
    if cached:
        return {"result": cached}

    hits = []
    for model, summary in zip(pair, summaries):
        rest = [h for h in retrieve(question, model_ids=[model]) if h["metadata"].get("chunk_type") != "summary"]
        hits += [summary] + rest[: config.TOP_K - 1]
    return {"hits": hits, "model_ids": pair, "collected": None}


def generate_step(state: RagState) -> dict:
    """ generate 노드: 프롬프트로 답하고 근거 검증·인용 출처·캐시 저장. {"result"}를 돌려준다. """
    question, hits, collected = state["question"], state["hits"], state.get("collected")
    pair = state.get("compare")
    if pair:
        system_prompt = COMPARE_PROMPT.format(a=pair[0], b=pair[1], rows=", ".join(COMPARE_ROWS))
        user_prompt = f"[문서]\n{build_context(hits)}"
    else:
        system_prompt = SYSTEM_PROMPT
        user_prompt = f"[문서]\n{build_context(hits)}\n\n[질문]\n{question}"
    response = get_chat_model().invoke([
        ("system", system_prompt),
        ("human", user_prompt),
    ])

    # 근거 검증(6단계): 표는 칸 단위로 먼저 검사해 문제 칸을 "확인되지 않음"으로 바꾸고,
    # 나머지 문장은 근거를 확인하지 못하면 빼고 보여 준다. 남은 인용이 없으면 거절
    checked = verify_table(response.content, hits, column_models=pair)
    if checked is None:
        # 비교표의 머리행(열 = 모델)이 정해진 모양이 아니면 어느 열이 어느 모델인지 확신할 수 없어 보여 주지 않는다
        return {"result": refuse(collected)}
    text, table_issues = checked
    issues = verify(text, hits)
    if issues:
        text = remove_sentences(text, issues)
    sources = cited_sources(text, hits)
    if not sources:
        return {"result": refuse(collected)}

    result = {"answer": text, "sources": sources, "collected": collected, "cached": False,
              "removed": len(table_issues) + len(issues)}
    cache.save(question, state.get("model_ids"), result, mode="compare" if pair else "qa")
    return {"result": result}


def route_after_retrieve(state: RagState) -> str:
    """ retrieve에서 이미 끝났으면(캐시 적중·거절) 바로 종료, 근거가 있으면 generate로 """
    return END if "result" in state else "generate"


@lru_cache
def get_rag_graph():
    builder = StateGraph(RagState)
    builder.add_node("retrieve", retrieve_step)
    builder.add_node("generate", generate_step)
    builder.add_edge(START, "retrieve")
    builder.add_conditional_edges("retrieve", route_after_retrieve, ["generate", END])
    builder.add_edge("generate", END)
    return builder.compile()


def answer(question: str, model_id: str | None = None) -> dict:
    """ RAG 파이프라인 실행. model_id가 있으면(화면에서 모델을 고른 경우)
        질문에 모델 이름이 없어도 그 모델 범위에서 답한다. 호출마다 새 state로 시작한다(체크포인터 없음). """
    return get_rag_graph().invoke({"question": question, "model_id": model_id})["result"]


def compare_models(model_a: str, model_b: str) -> dict:
    """ 두 모델 비교표. 같은 그래프(retrieve → generate)를 비교 경로로 실행한다.
        모델은 정렬해 질문 문구·표의 열 순서·캐시 키를 통일한다 (A,B와 B,A가 같은 결과·같은 캐시) """
    pair = sorted([model_a, model_b])
    question = COMPARE_QUESTION.format(a=pair[0], b=pair[1])
    return get_rag_graph().invoke({"question": question, "compare": pair})["result"]