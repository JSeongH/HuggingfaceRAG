from langchain_text_splitters import RecursiveCharacterTextSplitter
from huggingfacerag import config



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
            "metadata": {**base_metadata, "chunk_index": i},
        })
    return chunks

