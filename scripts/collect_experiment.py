import time

from huggingfacerag.ingest.collector import collect_models
from huggingfacerag.search.external import extract_model_keywords, matches_model, search_hub_models
from huggingfacerag.search.retriever import search
from huggingfacerag.store.vectordb import get_collection


QUESTIONS = [
    "Llama 3의 라이선스는 뭐야?",
    "Qwen2.5-7B는 어떤 언어를 지원해?",
]

print(f"시작 컬렉션 {get_collection().count()}개")
for q in QUESTIONS:
    print(f"\n[질문] {q}")
    keywords = extract_model_keywords(q)
    for keyword in keywords:
        start = time.perf_counter()
        ids = search_hub_models(keyword)
        result = collect_models(ids)
        elapsed = time.perf_counter() - start

        print(f"  {elapsed:.1f}초 | 검색어 {keyword!r} | 후보 {len(ids)}개")
        for model_id in ids:
            mark = "✅ 이름 맞음" if matches_model(model_id, keyword) else "❌ 이름 다름"
            print(f"  {mark} {model_id}")
        print(f"  추가 {len(result['added'])} / 건너뜀 {len(result['skipped'])} / 실패 {len(result['failed'])}")
        for model_id, error in result["failed"].items():
            print(f"  실패 {model_id}: {error}")

    for hit in search(q, k=3):
        meta = hit["metadata"]
        mark = "✅" if any(matches_model(meta["model_id"], k) for k in keywords) else "❌"
        print(f"  {hit['distance']:.3f} {mark} {meta['model_id']}::{meta['chunk_index']}")

print(f"\n끝 컬렉션 {get_collection().count()}개")
