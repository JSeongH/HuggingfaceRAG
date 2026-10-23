import hashlib
import json
from datetime import datetime, timedelta, timezone

from huggingfacerag import config
from huggingfacerag.llm import get_embeddings
from huggingfacerag.schema import CacheMetadata
from huggingfacerag.store.vectordb import get_cache_collection


def model_key(model_ids: list[str] | None) -> str:
    """ 질문한 모델 집합을 비교용 문자열로. 모델 이름이 없는 질문은 빈 문자열. """
    return "|".join(sorted(model_ids)) if model_ids else ""


def split_key(key: str) -> set[str]:
    return set(filter(None, key.split("|")))


def is_expired(meta: dict, now: datetime | None = None) -> bool:
    """ created_at이 없거나 형식·시간대가 잘못되면 만료로 본다 (조회가 예외로 멈추지 않게).
        now는 실험에서 시각을 고정할 때 쓴다. """
    now = now or datetime.now(timezone.utc)
    try:
        created = datetime.fromisoformat(meta["created_at"])
    except (KeyError, TypeError, ValueError):
        return True
    if created.tzinfo is None:
        return True
    return now - created >= timedelta(days=config.CACHE_MAX_AGE_DAYS)


def cache_id(question: str, model_ids: list[str] | None, mode: str = "qa") -> str:
    """ 캐시 id. 같은 질문이라도 모드(qa/compare)나 모델 집합이 다르면 다른 캐시 """
    return hashlib.sha256(f"{mode}\n{model_key(model_ids)}\n{question}".encode("utf-8")).hexdigest()


def lookup(question: str, model_ids: list[str] | None, mode: str = "qa") -> dict | None:
    """ 모델 집합이 같은 캐시 중 가장 가까운 질문을 찾아, CACHE_THRESHOLD 이하면 그 답을 돌려준다. """
    if model_ids == []:
        return None   # 모델 이름은 있는데 아직 저장된 모델이 없음 → 캐시도 있을 수 없음
    collection = get_cache_collection()
    if collection.count() == 0:
        return None

    result = collection.query(
        query_embeddings=[get_embeddings().embed_query(question)],
        n_results=1,
        # 모드(qa: 질의응답 / compare: 모델 비교표)가 다르면 절대 맞지 않게. mode 없는 옛 캐시는 어떤 조회에도 안 걸림
        where={"$and": [{"model_key": model_key(model_ids)}, {"mode": mode}]},
        include=["metadatas", "distances"],
    )
    if not result["ids"][0]:
        return None
    distance = result["distances"][0][0]
    if distance > config.CACHE_THRESHOLD:
        return None

    meta = result["metadatas"][0][0]
    if is_expired(meta):
        collection.delete(ids=result["ids"][0])   # 오래된 답은 지우고 새로 답한다 (6-2)
        return None
    sources = json.loads(meta["sources"])
    if any("kinds" not in s for s in sources):
        # 출처 유형이 없던 옛 형식 → 놓침으로 보고 새로 답한다.
        # 똑같은 질문이면 save()가 같은 id(model_key + 질문)로 덮어써 새 형식이 된다(삭제하지 않음)
        return None
    return {
        "answer": meta["answer"],
        "sources": sources,
        "collected": None,
        "cached": True,
        "cache_distance": distance,
        "removed": 0,   # 저장할 때 이미 검증을 통과한 답만 들어 있다
    }


def save(question: str, model_ids: list[str] | None, result: dict, mode: str = "qa") -> None:
    """ 출처가 있는 답만 저장한다. 같은 질문은 id(해시)가 같아 덮어쓴다. """
    if not result["sources"]:
        return   # 거절은 저장하지 않음: 외부 수집 후 나중엔 답할 수 있게 될 수 있다
    metadata: CacheMetadata = {
        "model_key": model_key(model_ids),
        "mode": mode,
        # 실제로 인용한 모델. 전체 검색(model_key="") 캐시도 근거가 바뀌면 지울 수 있게 (6-2)
        "source_models": "|".join(sorted({s["model_id"] for s in result["sources"]})),
        "answer": result["answer"],
        # Chroma 메타데이터에는 dict 목록을 넣을 수 없어 문자열로 저장
        "sources": json.dumps(result["sources"], ensure_ascii=False),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    get_cache_collection().upsert(
        # 같은 질문이라도 모드·모델 집합이 다르면 다른 캐시 (모델 A·B에 같은 "라이선스는?"을 물어도 덮어쓰지 않게)
        ids=[cache_id(question, model_ids, mode)],
        embeddings=[get_embeddings().embed_query(question)],
        documents=[question],
        metadatas=[metadata],
    )


def invalidate(model_ids: set[str]) -> int:
    """ 질문 범위(model_key)나 인용 출처(source_models)에 이 모델이 들어간 캐시를 지운다. 지운 개수를 돌려준다. """
    if not model_ids:
        return 0
    collection = get_cache_collection()
    got = collection.get(include=["metadatas"])
    # source_models가 없는 캐시(필드 추가 이전 형식)는 무엇을 인용했는지 알 수 없어 보수적으로 함께 지운다
    ids = [cid for cid, meta in zip(got["ids"], got["metadatas"])
           if "source_models" not in meta
           or model_ids & (split_key(meta.get("model_key", "")) | split_key(meta["source_models"]))]
    if ids:
        collection.delete(ids=ids)
    return len(ids)
