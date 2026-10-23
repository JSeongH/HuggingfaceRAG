from huggingfacerag.ingest.chunker import split_document
from huggingfacerag.llm import get_embeddings
from huggingfacerag.schema import ModelDocument, check_document
from huggingfacerag.store.vectordb import get_collection



def index_document(doc: ModelDocument) -> int:
    """ 문서 1개를 청크로 나눠 임베딩한 뒤 저장. 저장한 청크 수를 return """
    check_document(doc)   # 필드가 빠진 문서는 임베딩 전에 멈춘다 (요구사항 3)
    chunks = split_document(doc)
    if not chunks:
        return 0
    
    texts = [c["text"] for c in chunks]
    embeddings = get_embeddings().embed_documents(texts)

    collection = get_collection()
    collection.upsert(
        ids=[c["id"] for c in chunks],
        documents=texts,
        embeddings=embeddings,
        metadatas=[c["metadata"] for c in chunks],
    )
    # 조각 수가 줄었을 때 남는 옛 조각 삭제. upsert가 먼저라 실패하면 옛 데이터가 그대로 남는다 (6-2)
    new_ids = {c["id"] for c in chunks}
    old_ids = collection.get(where={"model_id": doc["model_id"]}, include=[])["ids"]
    stale = [i for i in old_ids if i not in new_ids]
    if stale:
        collection.delete(ids=stale)
    return len(chunks)