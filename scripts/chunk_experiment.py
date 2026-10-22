import json
from langchain_text_splitters import RecursiveCharacterTextSplitter
from huggingfacerag import config


path = config.RAW_DIR / "openai--whisper-large-v3.json"
doc = json.loads(path.read_text(encoding="utf-8"))
text = doc["text"]
print(f"본문 {len(text)}자")


# for size in [300, 1000, 3000]:
#     splitter = RecursiveCharacterTextSplitter(
#         chunk_size = size,
#         chunk_overlap = size // 10,
#     )
#     chunks = splitter.split_text(text)

#     avg = sum(len(c) for c in chunks) // len(chunks)
#     print(f"\n===== CHUNK_SIZE={size} : {len(chunks)}개, 평균 {avg}자 =====")
#     print(chunks[3])


from huggingfacerag.ingest.chunker import split_document

chunks = split_document(doc)
print(f"\n청크 {len(chunks)}개")
print(chunks[0]["id"])
print(chunks[0]["metadata"])


from huggingfacerag.store.vectordb import get_collection

col = get_collection()
print(f"\n컬렉션: {col.name}, 저장된 청크: {col.count()}개")
print("같은 객체인가?", get_collection() is col)