from huggingface_hub import HfApi, ModelCard, hf_hub_download
from huggingfacerag import config
from huggingfacerag.schema import ModelDocument
from datetime import datetime, timezone
from pathlib import Path
import json
import os




def list_model_ids() -> list[str]:
    api = HfApi()
    return [m.id for m in api.list_models(author=config.HF_ORG)]


def fetch_model_card(model_id: str, sha: str | None = None) -> ModelDocument:
    """ sha(저장소 버전)에 고정해 카드를 읽는다. sha를 안 주면 현재 버전을 조회한다. """
    sha = sha or HfApi().model_info(model_id).sha
    # ModelCard.load()에는 버전 지정 인자가 없어, 확인한 sha로 README를 받아 읽는다 → 본문과 sha가 같은 버전 (6-2)
    card = ModelCard.load(hf_hub_download(model_id, "README.md", revision=sha))
    return {
        "model_id" : model_id,
        "title" : model_id,
        "source_url" : config.HF_BASE_URL + model_id,
        "source_type" : "hf",
        "fetched_at" : datetime.now(timezone.utc).isoformat(),
        # 저장소 버전 id. 카드가 바뀌면 달라져서 재수집 여부를 판단하는 데 쓴다
        "sha" : sha,
        "card_data" : card.data.to_dict(),
        "text" : card.text,
    }


def raw_path(model_id: str) -> Path:
    return config.RAW_DIR / (model_id.replace("/", "--") + ".json")


def save_raw(doc: dict) -> Path:
    """ 임시 파일에 다 쓴 뒤 교체한다. 쓰다가 실패해도 기존 파일은 그대로 남는다. """
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    path = raw_path(doc["model_id"])
    # 동시에 같은 모델을 저장해도 임시 파일이 겹치지 않게 프로세스 번호를 붙인다
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(doc, indent=4, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)   # 같은 폴더 안 교체는 원자적
    return path
