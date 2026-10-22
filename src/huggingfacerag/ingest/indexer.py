from huggingfacerag.ingest.chunker import split_document
from huggingfacerag.llm import get_embeddings
from huggingfacerag.store.vectordb import get_collection



def index_document(doc: dict) -> int:
    """ 문서 1개를 청크로 나눠 임베딩한 뒤 저장. 저장한 청크 수를 return """
    chunks = split_document(doc)
    if not chunks:
        return 0
    
    texts = [c["text"] for c in chunks]
    embeddings = get_embeddings().embed_documents(texts)

    get_collection().upsert(
        ids=[c["id"] for c in chunks],
        documents=texts,
        embeddings=embeddings,
        metadatas=[c["metadata"] for c in chunks],
    )
    return len(chunks)