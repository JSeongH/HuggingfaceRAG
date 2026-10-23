from langchain_text_splitters import RecursiveCharacterTextSplitter
from huggingfacerag import config
from huggingfacerag.schema import DOCUMENT_ONLY_FIELDS, METADATA_FILTER_FIELDS, ChunkMetadata, ModelDocument, ModelMetadata



# 요약 조각용 문장 틀: (card_data 키, 문장). {model}과 {value}는 나중에 채운다
# 임베딩은 "키: 값" 나열보다 문장을 잘 잡고, 질문과 같은 언어가 있으면 더 가까워짐 (2-5 실험)
SUMMARY_TEMPLATES = [
    ("license", "The license of {model} is {value}. {model}의 라이선스는 {value}이다."),
    ("pipeline_tag", "{model} is a {value} model. {model}는 {value} 작업용 모델이다."),
    ("library_name", "{model} uses the {value} library. {model}는 {value} 라이브러리를 사용한다."),
    ("base_model", "The base model of {model} is {value}. {model}의 base model은 {value}이다."),
    ("datasets", "{model} has dataset : {value}. {model}은 {value}의 데이터를 가지고 있다."),
    ("tags", "Tags of {model}: {value}. {model}의 태그: {value}."),
]

def split_document(doc: ModelDocument) -> list[dict]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size = config.CHUNK_SIZE,
        chunk_overlap = config.CHUNK_OVERLAP,
    )

    # 조각 메타데이터(ChunkMetadata) = 원본 필드 - 본문·YAML + chunk_index·chunk_type
    base_metadata = {k: v for k, v in doc.items() if k not in DOCUMENT_ONLY_FIELDS}

    chunks = []
    for i, piece in enumerate(splitter.split_text(doc["text"])):
        body_meta: ChunkMetadata = {**base_metadata, "chunk_index": i, "chunk_type": "body"}
        chunks.append({"id": f"{doc["model_id"]}::{i}", "text": piece, "metadata": body_meta})
    summary_meta: ChunkMetadata = {**base_metadata, "chunk_index": -1, "chunk_type": "summary"}
    chunks.append({"id": f"{doc["model_id"]}::summary", "text": build_summary_text(doc), "metadata": summary_meta})
    return chunks


def build_summary_text(doc: dict) -> str:
    """ card_data의 핵심 정보를 영어·한국어 문장으로 만든다. 없는 필드는 문장을 생략한다. """
    model = doc["model_id"]
    card_data = doc["card_data"]
    sentences = []

    for key, template in SUMMARY_TEMPLATES:
        value = card_data.get(key)
        if not value:
            continue
        if isinstance(value, list):
            value = ", ".join(value)
        sentences.append(template.format(model=model, value=value))

    languages = card_data.get("language")
    if languages:
        if isinstance(languages, str):
            languages = [languages]
        sentences.append(f"{model} supports {len(languages)} languages. {model}는 {len(languages)}개 언어를 지원한다.")

    return "\n".join(sentences)

def field_values(card_data: dict, key: str) -> list[str]:
    """ card_data 값을 목록으로 정규화 (문자열 → [문자열], 없음 → []). 비교는 소문자·앞뒤 공백 제거 """
    value = card_data.get(key)
    if not value:
        return []
    if not isinstance(value, list):
        value = [value]
    return [str(v).strip().lower() for v in value if str(v).strip()]


def build_metadata_record(doc: ModelDocument) -> dict:
    """ 항목 메타데이터 컬렉션(8-6)에 넣을 문서 1개: {"id", "text", "metadata"}.
        텍스트 = 요약 조각 문장 + 언어 코드 문장(요약 조각은 언어 개수만 적어서). 메타데이터 = 출처 필드 + 필터 필드 """
    base = {k: v for k, v in doc.items() if k not in DOCUMENT_ONLY_FIELDS}
    filters = {field: "|".join(field_values(doc["card_data"], key)) for field, key in METADATA_FILTER_FIELDS.items()}
    text = build_summary_text(doc)
    if filters["languages"]:
        model = doc["model_id"]
        codes = ", ".join(filters["languages"].split("|"))
        text += f"\n{model} supports languages: {codes}. {model}의 지원 언어 코드: {codes}."
    metadata: ModelMetadata = {**base, **filters}
    return {"id": doc["model_id"], "text": text, "metadata": metadata}
