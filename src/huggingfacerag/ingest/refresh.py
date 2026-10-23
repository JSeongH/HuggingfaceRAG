import json

from huggingface_hub import HfApi

from huggingfacerag.ingest.indexer import index_document
from huggingfacerag.ingest.loaders import fetch_model_card, raw_path, save_raw
from huggingfacerag.rag import cache
from huggingfacerag.store.vectordb import get_collection, get_metadata_collection


def raw_sha(model_id: str) -> str | None:
    """ raw 원본의 sha. 파일이 없거나 깨져 있으면 None → is_current가 False → 다시 받는다 """
    try:
        return json.loads(raw_path(model_id).read_text(encoding="utf-8")).get("sha")
    except (OSError, ValueError):
        return None


def is_current(model_id: str, sha: str) -> bool:
    """ 갱신 완료 = ① 그 모델의 모든 조각이 이 sha ② 요약 조각이 있음 ③ 항목 메타데이터 문서도 이 sha(8-6) ④ raw 원본도 이 sha.
        잔여 조각 삭제·메타데이터·raw 저장 중 어디서 실패해도 넷 중 하나가 어긋나 다음 실행에서 재시도된다. """
    got = get_collection().get(where={"model_id": model_id}, include=["metadatas"])
    if f"{model_id}::summary" not in got["ids"]:
        return False
    if any(meta.get("sha") != sha for meta in got["metadatas"]):
        return False   # 옛 조각(옛 sha 또는 sha 없음)이 남아 있음
    metadata = get_metadata_collection().get(ids=[model_id], include=["metadatas"])["metadatas"]
    if not metadata or metadata[0].get("sha") != sha:
        return False
    return raw_sha(model_id) == sha


def refresh_models(model_ids: list[str]) -> dict:
    """ sha가 바뀌었거나 갱신이 덜 끝난 모델만 다시 받아 저장한다. """
    api = HfApi()
    result = {"updated": [], "unchanged": [], "failed": {}, "cache_removed": 0}
    for model_id in model_ids:
        try:
            sha = api.model_info(model_id).sha
            if is_current(model_id, sha):
                result["unchanged"].append(model_id)
                continue
            result["cache_removed"] += cache.invalidate({model_id})   # 1. 캐시 먼저 (항상 안전)
            doc = fetch_model_card(model_id, sha=sha)                  # 2. 확인한 sha에 고정
            index_document(doc)                                         # 3. upsert → 잔여 조각 삭제
            save_raw(doc)                                               # 4. 모두 성공한 뒤 원본 보관
            result["updated"].append(model_id)
        except Exception as e:
            # 실패한 모델은 is_current가 False로 남아 다음 실행에서 다시 시도된다
            result["failed"][model_id] = f"{type(e).__name__}: {e}"
    return result
