from langchain_text_splitters import RecursiveCharacterTextSplitter
from huggingfacerag import config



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