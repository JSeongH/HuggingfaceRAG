from huggingfacerag.ingest.indexer import index_document
from huggingfacerag.ingest.loaders import fetch_model_card, save_raw
from huggingfacerag.store.vectordb import get_collection, get_metadata_collection


def is_indexed(model_id: str) -> bool:
    """ 이미 저장된 모델인지: 요약 조각(모든 모델에 ::summary가 하나씩)과 항목 메타데이터 문서가 모두 있고 sha가 같아야 한다.
        조각만 저장하고 메타데이터 저장에서 실패한 모델은 False → 다음 수집에서 다시 저장 (8-6) """
    summary = get_collection().get(ids=[f"{model_id}::summary"], include=["metadatas"])["metadatas"]
    metadata = get_metadata_collection().get(ids=[model_id], include=["metadatas"])["metadatas"]
    return bool(summary) and bool(metadata) and summary[0].get("sha") == metadata[0].get("sha")


def indexed_model_ids() -> list[str]:
    """ 저장된 모든 모델의 id. (모델마다 summary 조각이 하나씩이라 그것만 가져온다) """
    metadatas = get_collection().get(where={"chunk_type": "summary"}, include=["metadatas"])["metadatas"]
    return [m["model_id"] for m in metadatas]


def collect_models(model_ids: list[str]) -> dict:
    """ 아직 없는 모델만 카드를 받아 raw 보관 + 벡터 DB 저장한다. """
    result = {"added": [], "skipped": [], "failed": {}}
    for model_id in model_ids:
        if is_indexed(model_id):
            result["skipped"].append(model_id)
            continue
        try:
            doc = fetch_model_card(model_id)
            save_raw(doc)
            index_document(doc)
            result["added"].append(model_id)
        except Exception as e:
            # README 없는 모델(404) 등. 하나가 실패해도 나머지는 계속
            result["failed"][model_id] = f"{type(e).__name__}: {e}"
    return result
