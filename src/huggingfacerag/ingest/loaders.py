from huggingface_hub import HfApi, ModelCard
from huggingfacerag import config
from datetime import datetime, timezone
from pathlib import Path
import json




def list_model_ids() -> list[str]:
    api = HfApi()
    return [m.id for m in api.list_models(author=config.HF_ORG)]


def fetch_model_card(model_id: str) -> dict:
    card = ModelCard.load(model_id)
    return {
        "model_id" : model_id,
        "title" : model_id,
        "source_url" : config.HF_BASE_URL + model_id,
        "source_type" : "hf",
        "fetched_at" : datetime.now(timezone.utc).isoformat(),
        "card_data" : card.data.to_dict(),
        "text" : card.text,
    }


def save_raw(doc: dict) -> Path:
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    filename = doc["model_id"].replace("/", "--") + ".json"
    path = config.RAW_DIR / filename
    path.write_text(json.dumps(doc, indent=4, ensure_ascii=False), encoding="utf-8")
    return path