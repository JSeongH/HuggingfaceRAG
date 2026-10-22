import json
from huggingfacerag import config
from huggingfacerag.ingest.indexer import index_document
from huggingfacerag.store.vectordb import get_collection



total = 0
for path in sorted(config.RAW_DIR.glob("*.json")):
    doc = json.loads(path.read_text(encoding="utf-8"))
    try:
        n = index_document(doc)
        total += n
        print(f"{doc['model_id']}: {n}개")
    except Exception as e:
        print(f"실패 {path.name}: {type(e).__name__}: {e}")

print(f"\n이번 실행 {total}개 / 컬렉션 전체 {get_collection().count()}개")