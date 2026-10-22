from huggingfacerag.llm import get_embeddings
from huggingfacerag.store.vectordb import get_collection
from huggingfacerag import config


def search(query: str, k: int) -> list[dict]:
    """ 질문과 가까운 청크 k개를 거리 순으로 돌려준다. (거리: 작을수록 비슷) """
    query_embedding = get_embeddings().embed_query(query)

    result = get_collection().query(
        query_embeddings=[query_embedding],
        n_results=k,
        include=["documents", "metadatas", "distances"],
    )

    hits = []
    for text, metadata, distance in zip(
        result["documents"][0], result["metadatas"][0], result["distances"][0]
    ):
        hits.append({"text": text, "metadata": metadata, "distance": distance})
    return hits


def retrieve(query: str) -> list[dict]:
    """ 근거로 쓸 만큼 가까운 청크만 돌려준다. 빈 리스트면 내부 문서에 근거가 없다는 뜻. """
    hits = search(query, k=config.TOP_K)
    return [h for h in hits if h["distance"] <= config.MAX_DISTANCE]