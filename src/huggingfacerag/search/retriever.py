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


def retrieve(query: str, model_ids: list[str] | None = None) -> list[dict]:
    """ 근거로 쓸 만큼 가까운 청크만 돌려준다. 빈 리스트면 내부 문서에 근거가 없다는 뜻. """
    hits = search(query, k=config.TOP_K, model_ids=model_ids)
    return [h for h in hits if h["distance"] <= config.MAX_DISTANCE]