import re

from huggingfacerag.llm import get_embeddings
from huggingfacerag.store.vectordb import get_collection
from huggingfacerag import config


def search(query: str, k: int, model_ids: list[str] | None = None) -> list[dict]:
    """ 질문과 가까운 청크 k개를 거리 순으로 돌려준다. (거리: 작을수록 비슷)
        model_ids가 있으면 그 모델들 안에서만 찾는다. """
    query_embedding = get_embeddings().embed_query(query)
    where = {"model_id": {"$in": model_ids}} if model_ids else None

    result = get_collection().query(
        query_embeddings=[query_embedding],
        n_results=k,
        where=where,
        include=["documents", "metadatas", "distances"],
    )

    hits = []
    for text, metadata, distance in zip(
        result["documents"][0], result["metadatas"][0], result["distances"][0]
    ):
        hits.append({"text": text, "metadata": metadata, "distance": distance})
    return hits


def content_key(hit: dict) -> str:
    """ 모델 이름을 뺀 본문. 양자화판처럼 이름만 다르고 내용이 같은 조각을 같은 것으로 본다. """
    model_id = hit["metadata"]["model_id"]
    text = hit["text"].replace(model_id, "").replace(model_id.split("/")[-1], "")
    return re.sub(r"\s+", " ", text).strip()


def drop_duplicates(hits: list[dict]) -> list[dict]:
    """ 거리 순서를 지키면서 본문이 같은 조각은 처음 것(가장 가까운 것)만 남긴다. """
    seen = set()
    unique = []
    for hit in hits:
        key = content_key(hit)
        if key in seen:
            continue
        seen.add(key)
        unique.append(hit)
    return unique


def retrieve(query: str, model_ids: list[str] | None = None) -> list[dict]:
    """ 근거로 쓸 만큼 가까운 청크만 돌려준다. 빈 리스트면 내부 문서에 근거가 없다는 뜻. """
    # 넉넉히 가져와 중복을 뺀 뒤 TOP_K개만 쓴다 (같은 내용이 자리를 다 차지하지 않게)
    hits = drop_duplicates(search(query, k=config.RETRIEVE_CANDIDATES, model_ids=model_ids))[:config.TOP_K]
    # 범위를 좁힌 검색은 이름 필터가 다른 모델을 막으므로 기준값이 다르다 (config 주석 참고)
    max_distance = config.SCOPED_MAX_DISTANCE if model_ids else config.MAX_DISTANCE
    return [h for h in hits if h["distance"] <= max_distance]