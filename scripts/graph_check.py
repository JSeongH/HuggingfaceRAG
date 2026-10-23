"""
LangGraph 파이프라인을 실제로 실행해 노드 실행 순서와 출처 유형을 확인한다 (answer를 가짜로 바꾸지 않음).
  uv run python scripts/graph_check.py
⚠️ 실제 DB·LLM을 쓴다. 정상 질문의 답은 실제 캐시에 저장된다(정상 사용과 같음).
   5번이 만든 실험용 캐시 1건은 끝에 그 id만 지운다.
"""
import hashlib
import json

from huggingfacerag.rag import cache
from huggingfacerag.rag.generator import SOURCE_KIND, cited_sources, get_rag_graph
from huggingfacerag.store.vectordb import get_cache_collection

MODEL = "openai/whisper-large-v3"
results = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'} | {name}" + (f" ({detail})" if detail else ""))


def run(question: str, model_id: str | None = None) -> tuple[list[str], dict]:
    """ 그래프를 실행하며 실행된 노드 이름을 순서대로 모은다 """
    nodes, result = [], None
    for update in get_rag_graph().stream({"question": question, "model_id": model_id}, stream_mode="updates"):
        for node, output in update.items():
            nodes.append(node)
            result = output.get("result", result)
    return nodes, result


def cache_id(question: str, model_ids: list[str] | None) -> str:
    return hashlib.sha256(f"{cache.model_key(model_ids)}\n{question}".encode("utf-8")).hexdigest()


# 1. 구조
graph = get_rag_graph().get_graph()
check("1 구조: retrieve·generate 두 노드", sorted(n for n in graph.nodes if not n.startswith("__")) == ["generate", "retrieve"])

# 4. 정상 질문 → retrieve → generate, 출처마다 kinds
q = "어떤 작업에 쓰는 모델이야? (그래프 확인)"
# 지난 실행이 남긴 이 질문의 캐시를 먼저 지운다 — 남아 있으면 generate를 거치지 않아 4번을 시험하지 못한다
get_cache_collection().delete(ids=[cache_id(q, [MODEL])])
nodes, r = run(q, MODEL)
check("4 정상 → retrieve → generate, 출처 유형 있음",
      nodes == ["retrieve", "generate"] and r["sources"] and all(s.get("kinds") for s in r["sources"]),
      f"노드 {nodes}, 유형 {[s.get('kinds') for s in r['sources']]}")

# 2. 같은 질문 다시 → 캐시 적중 → retrieve만
nodes, r = run(q, MODEL)
check("2 캐시 적중 → retrieve만", nodes == ["retrieve"] and r["cached"], f"노드 {nodes}")

# 3. 거절(모델 이름 없음 + 근거 없음) → retrieve만
nodes, r = run("오늘 서울 날씨는?")
check("3 거절 → retrieve만", nodes == ["retrieve"] and r["sources"] == [], f"노드 {nodes}")

# 5. 옛 형식 캐시(kinds 없음)가 적중할 조건 → 놓침 → generate 실행, 같은 질문이라 같은 id로 덮어써 kinds가 생김
old_q = "라이선스 알려줘 (옛 캐시 확인)"
cache.save(old_q, [MODEL], {"answer": "옛 형식 답[1]",
                            "sources": [{"nos": [1], "title": MODEL, "url": "u", "model_id": MODEL}]})   # kinds 없음
nodes, r = run(old_q, MODEL)
saved = get_cache_collection().get(ids=[cache_id(old_q, [MODEL])], include=["metadatas"])["metadatas"]
new_kinds = all("kinds" in s for s in json.loads(saved[0]["sources"])) if saved else False
check("5 옛 캐시 → 놓침 → generate, 같은 id가 새 형식으로", nodes == ["retrieve", "generate"] and not r["cached"] and new_kinds,
      f"노드 {nodes}, 덮어쓴 캐시에 kinds {new_kinds}")
get_cache_collection().delete(ids=[cache_id(old_q, [MODEL])])   # 이 실험이 만든 캐시 1건만 정리

# 6. 같은 URL의 메타데이터(summary)·카드 본문(body)을 함께 인용 → 두 유형 모두
hits = [{"text": "a", "metadata": {"title": MODEL, "source_url": "u1", "model_id": MODEL, "chunk_type": "summary"}},
        {"text": "b", "metadata": {"title": MODEL, "source_url": "u1", "model_id": MODEL, "chunk_type": "body"}}]
srcs = cited_sources("답[1][2]", hits)
check("6 같은 URL 두 유형 동시 인용", len(srcs) == 1 and srcs[0]["kinds"] == [SOURCE_KIND["summary"], SOURCE_KIND["body"]],
      f"{srcs}")

print(f"\n결과: {sum(results)}/{len(results)} PASS")
