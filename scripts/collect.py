from huggingfacerag.ingest.loaders import list_model_ids, fetch_model_card, save_raw


ok, skipped = 0, 0
ids = list_model_ids()
print(f"모델 {len(ids)}개")
for model_id in ids:
    try:
        doc = fetch_model_card(model_id)
        save_raw(doc)
        ok += 1
    except Exception as e:
        print(f"건너뜀 {model_id}: {type(e).__name__} : {e}")
        skipped += 1
print(f"성공 {ok} / 건너뜀 {skipped}")