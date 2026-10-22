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