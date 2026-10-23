from huggingfacerag.ingest.collector import indexed_model_ids
from huggingfacerag.ingest.refresh import refresh_models


# 저장된 모든 모델을 확인해 바뀐 것만 다시 받는다.
# ⚠️ 6-2 이전에 저장된 모델은 sha 기록이 없어 첫 실행 때 전부 다시 받는다 (모델당 약 3초)
ids = indexed_model_ids()
print(f"저장된 모델 {len(ids)}개 확인 중...")
result = refresh_models(ids)
print(f"다시 저장 {len(result['updated'])} / 그대로 {len(result['unchanged'])} / 실패 {len(result['failed'])} / 지운 캐시 {result['cache_removed']}")
for model_id, error in result["failed"].items():
    print(f"  실패 {model_id}: {error}")
