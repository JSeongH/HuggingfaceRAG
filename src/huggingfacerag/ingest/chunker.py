from langchain_text_splitters import RecursiveCharacterTextSplitter
from huggingfacerag import config



SUMMARY_FIELDS = [
    ("License", "license"),
    ("Task (pipeline_tag)", "pipeline_tag"),
    ("Library", "library_name"),
    ("Base model", "base_model"),
    ("Datasets", "datasets"),
    ("Tags", "tags"),
]
EXCLUDED_FIELDS = ("text", "card_data")

def split_document(doc: dict) -> list[dict]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size = config.CHUNK_SIZE,
        chunk_overlap = config.CHUNK_OVERLAP,
    )

    base_metadata = {k: v for k, v in doc.items() if k not in EXCLUDED_FIELDS}

    chunks = []
    for i, piece in enumerate(splitter.split_text(doc["text"])):
        chunks.append({
            "id": f"{doc["model_id"]}::{i}",
            "text": piece,
            "metadata": {**base_metadata, "chunk_index": i, "chunk_type": "body"},
        })
    chunks.append({
        "id": f"{doc["model_id"]}::summary",
        "text": build_summary_text(doc),
        "metadata": {**base_metadata, "chunk_index": -1, "chunk_type": "summary"},
    })
    return chunks


def build_summary_text(doc: dict) -> str:
    """ card_data의 핵심 필드를 한 덩어리 텍스트로 만든다. 없는 필드는 줄을 생략한다. """
    card_data = doc["card_data"]
    lines = [f"Model: {doc['model_id']}"]

    for label, key in SUMMARY_FIELDS:
        value = card_data.get(key)
        if not value:
            continue
        if isinstance(value, list):
            value = ", ".join(value)
        lines.append(f"{label}: {value}")

    languages = card_data.get("language")
    if languages:
        if isinstance(languages, str):
            languages = [languages]
        # language에 노르웨이어를 뜻하는 언어 코드 "no"가 YAML(구버전 규칙)으로인해 False가 되는 문제 발생
        # 만약 language에서 Flase가 나온다면 "no"로 복원
        languages = ["no" if x is False else x for x in languages]
        lines.append(f"Languages ({len(languages)}): {", ".join(languages)}")

    return "\n".join(lines)