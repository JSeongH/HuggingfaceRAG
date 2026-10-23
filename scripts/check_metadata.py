"""
저장된 자료가 schema.py 정의와 맞는지 확인한다 (요구사항 3). 읽기만 한다.
  uv run python scripts/check_metadata.py
⚠️ 필드가 "있는지"와 값 몇 가지(chunk_type, sha 일치)만 본다. 값의 타입·내용까지 검증하지는 않는다.
"""
import json
import sys
from collections import defaultdict

import chromadb

from huggingfacerag import config
from huggingfacerag.ingest.chunker import field_values
from huggingfacerag.schema import (METADATA_FILTER_FIELDS, CacheMetadata, ChunkMetadata, ModelDocument, ModelMetadata,
                                   missing_fields)

problems = []

# 확인만 한다: vectordb.get_collection()은 없으면 만들기(get_or_create) 때문에 쓰지 않고, 있는 것만 연다
# 폴더만 있고 DB 파일이 없으면 PersistentClient가 새 DB를 만들 수 있으므로 파일까지 확인한다
DB_FILE = config.VECTORDB_DIR / "chroma.sqlite3"
if not DB_FILE.is_file():
    print(f"❌ 벡터 DB 파일 없음: {DB_FILE}")
    sys.exit(1)
client = chromadb.PersistentClient(path=str(config.VECTORDB_DIR))
existing = {c.name for c in client.list_collections()}
if config.COLLECTION_NAME not in existing:
    print(f"❌ 근거 문서 컬렉션 없음: {config.COLLECTION_NAME}")
    sys.exit(1)
documents = client.get_collection(config.COLLECTION_NAME)
# 캐시는 첫 답변 전에는 없을 수 있다 → 없으면 0개로 본다 (만들지 않음)
cache_collection = client.get_collection(config.CACHE_COLLECTION_NAME) if config.CACHE_COLLECTION_NAME in existing else None


def report(kind: str, name: str, detail: str) -> None:
    problems.append(f"[{kind}] {name}: {detail}")


# 1. 원본 문서 (data/raw)
raw_sha = {}
for path in sorted(config.RAW_DIR.glob("*.json")):
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        report("raw", path.name, f"JSON 읽기 실패 {e}")
        continue
    if missing := missing_fields(doc, ModelDocument):
        report("raw", path.name, f"필드 없음 {missing}")
    raw_sha[doc.get("model_id")] = doc.get("sha")

# 2. 근거 조각 (model_documents)
got = documents.get(include=["metadatas"])
chunk_shas = defaultdict(set)
has_summary = set()
for chunk_id, meta in zip(got["ids"], got["metadatas"]):
    if missing := missing_fields(meta, ChunkMetadata):
        report("chunk", chunk_id, f"필드 없음 {missing}")
    if meta.get("chunk_type") not in ("body", "summary"):
        report("chunk", chunk_id, f"chunk_type 값 {meta.get('chunk_type')!r}")
    if meta.get("chunk_type") == "summary":
        has_summary.add(meta["model_id"])
    chunk_shas[meta.get("model_id")].add(meta.get("sha"))

# 3. 원본 ↔ 조각 대응, sha 일치 (6-2 "갱신 완료" 조건과 같은 기준)
indexed = set(chunk_shas)
for model_id in sorted(indexed - has_summary):
    report("chunk", model_id, "요약 조각 없음")
for model_id in sorted(set(raw_sha) - indexed):
    report("raw", model_id, "raw는 있는데 조각이 없음")
for model_id in sorted(indexed - set(raw_sha)):
    report("chunk", model_id, "조각은 있는데 raw가 없음")
sha_mismatch = [m for m in indexed & set(raw_sha)
                if raw_sha[m] is not None and chunk_shas[m] != {raw_sha[m]}]
for model_id in sorted(sha_mismatch):
    report("sha", model_id, f"raw {raw_sha[model_id][:8]} ↔ 조각 {sorted(str(s)[:8] for s in chunk_shas[model_id])}")

# 4. 항목 메타데이터 (model_metadata, 8-6): 모델 id 집합 == raw, sha == raw, 필터 필드 값 == raw card_data 정규화 값
raw_docs = {}
for path in sorted(config.RAW_DIR.glob("*.json")):
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        raw_docs[doc["model_id"]] = doc
    except (ValueError, KeyError):
        pass   # 1번에서 이미 보고함
metadata_got = (client.get_collection(config.METADATA_COLLECTION_NAME).get(include=["metadatas"])
                if config.METADATA_COLLECTION_NAME in existing else {"ids": [], "metadatas": []})
if config.METADATA_COLLECTION_NAME not in existing:
    report("metadata", config.METADATA_COLLECTION_NAME, "컬렉션 없음 (scripts/index_metadata.py로 채우기)")
for model_id in sorted(set(raw_docs) - set(metadata_got["ids"])):
    report("metadata", model_id, "raw는 있는데 메타데이터 문서가 없음")
for model_id, meta in zip(metadata_got["ids"], metadata_got["metadatas"]):
    if model_id not in raw_docs:
        report("metadata", model_id, "메타데이터 문서는 있는데 raw가 없음")
        continue
    if missing := missing_fields(meta, ModelMetadata):
        report("metadata", model_id, f"필드 없음 {missing}")
    if meta.get("sha") != raw_docs[model_id].get("sha"):
        report("metadata", model_id, "sha가 raw와 다름")
    for field, key in METADATA_FILTER_FIELDS.items():
        if meta.get(field) != "|".join(field_values(raw_docs[model_id]["card_data"], key)):
            report("metadata", model_id, f"{field} 값이 raw card_data와 다름")

# 5. 답변 캐시 (answer_cache)
cache_got = cache_collection.get(include=["metadatas"]) if cache_collection else {"ids": [], "metadatas": []}
for cache_id, meta in zip(cache_got["ids"], cache_got["metadatas"]):
    if missing := missing_fields(meta, CacheMetadata):
        report("cache", cache_id[:12], f"필드 없음 {missing}")

with_sha = sum(1 for m in indexed if raw_sha.get(m) is not None and chunk_shas[m] == {raw_sha[m]})
print(f"원본 {len(raw_sha)}개 · 조각 {len(got['ids'])}개(모델 {len(indexed)}개) · 항목 메타데이터 {len(metadata_got['ids'])}개 · "
      f"캐시 {len(cache_got['ids'])}개")
print(f"sha가 raw·조각 모두 기록되고 일치하는 모델: {with_sha}/{len(indexed)} (sha 없음 = 6-2 이전 자료, 재수집 대상)")
print(f"\n문제 {len(problems)}개")
for p in problems[:30]:
    print("  " + p)
if len(problems) > 30:
    print(f"  ... 외 {len(problems) - 30}개")
sys.exit(1 if problems else 0)
