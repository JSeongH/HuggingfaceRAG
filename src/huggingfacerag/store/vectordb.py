from functools import lru_cache
import chromadb

from huggingfacerag import config



@lru_cache
def get_collection():
    client = chromadb.PersistentClient(path=str(config.VECTORDB_DIR))
    return client.get_or_create_collection(
        name=config.COLLECTION_NAME,
        configuration={"hnsw": {"space": "cosine"}}
    )


@lru_cache
def get_cache_collection():
    """ 답변 캐시용 컬렉션. 질문 임베딩과 답변·출처를 저장한다. """
    client = chromadb.PersistentClient(path=str(config.VECTORDB_DIR))
    return client.get_or_create_collection(
        name=config.CACHE_COLLECTION_NAME,
        configuration={"hnsw": {"space": "cosine"}}
    )

@lru_cache
def get_metadata_collection():
    """ 항목 메타데이터 컬렉션(8-6). 모델 1개 = 문서 1개, id = model_id """
    client = chromadb.PersistentClient(path=str(config.VECTORDB_DIR))
    return client.get_or_create_collection(
        name=config.METADATA_COLLECTION_NAME,
        configuration={"hnsw": {"space": "cosine"}}
    )
