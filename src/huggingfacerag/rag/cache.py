import hashlib
import json
from datetime import datetime, timezone

from huggingfacerag import config
from huggingfacerag.llm import get_embeddings
from huggingfacerag.store.vectordb import get_cache_collection


def model_key(model_ids: list[str] | None) -> str:
    """ 질문한 모델 집합을 비교용 문자열로. 모델 이름이 없는 질문은 빈 문자열. """
    return "|".join(sorted(model_ids)) if model_ids else ""


def lookup(question: str, model_ids: list[str] | None) -> dict | None:
    """ 모델 집합이 같은 캐시 중 가장 가까운 질문을 찾아, CACHE_THRESHOLD 이하면 그 답을 돌려준다. """
    if model_ids == []:
        return None   # 모델 이름은 있는데 아직 저장된 모델이 없음 → 캐시도 있을 수 없음
    collection = get_cache_collection()
    if collection.count() == 0:
        return None

    result = collection.query(
        query_embeddings=[get_embeddings().embed_query(question)],
        n_results=1,
        where={"model_key": model_key(model_ids)},
        include=["metadatas", "distances"],
    )
    if not result["ids"][0]:
        return None
    distance = result["distances"][0][0]
    if distance > config.CACHE_THRESHOLD:
        return None

    meta = result["metadatas"][0][0]
    return {
        "answer": meta["answer"],
        "sources": json.loads(meta["sources"]),
        "collected": None,
        "cached": True,
        "cache_distance": distance,
        "removed": 0,   # 저장할 때 이미 검증을 통과한 답만 들어 있다
    }


def save(question: str, model_ids: list[str] | None, result: dict) -> None:
    """ 출처가 있는 답만 저장한다. 같은 질문은 id(해시)가 같아 덮어쓴다. """
    if not result["sources"]:
        return   # 거절은 저장하지 않음: 외부 수집 후 나중엔 답할 수 있게 될 수 있다
    get_cache_collection().upsert(
        ids=[hashlib.sha256(question.encode("utf-8")).hexdigest()],
        embeddings=[get_embeddings().embed_query(question)],
        documents=[question],
        metadatas=[{
            "model_key": model_key(model_ids),
            "answer": result["answer"],
            # Chroma 메타데이터에는 dict 목록을 넣을 수 없어 문자열로 저장
            "sources": json.dumps(result["sources"], ensure_ascii=False),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }],
    )
