"""
data/raw의 원본으로 항목 메타데이터 컬렉션(model_metadata, 8-6)을 채운다. HF를 부르지 않는다.
id = model_id로 upsert하므로 다시 돌려도 개수가 같다. 기존 컬렉션(model_documents·answer_cache)은 건드리지 않는다.
  uv run python scripts/index_metadata.py
"""
import json

from huggingfacerag import config
from huggingfacerag.ingest.indexer import index_metadata
from huggingfacerag.store.vectordb import get_metadata_collection


def main() -> None:
    done, failed = 0, 0
    for path in sorted(config.RAW_DIR.glob("*.json")):
        try:
            index_metadata(json.loads(path.read_text(encoding="utf-8")))
            done += 1
        except Exception as e:
            failed += 1
            print(f"실패 {path.name}: {type(e).__name__}: {e}")
    print(f"이번 실행 {done}개 저장 · 실패 {failed}개 / 메타데이터 컬렉션 전체 {get_metadata_collection().count()}개")


if __name__ == "__main__":
    main()
