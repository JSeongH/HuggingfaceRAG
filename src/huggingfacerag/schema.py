"""
저장 자료의 메타데이터 정의 (요구사항 3).

자료는 세 곳에 저장된다.
  ModelDocument  data/raw/*.json   HF 모델 카드 1개. 다시 저장할 때 HF를 부르지 않기 위해 보관한다.
                                   카드 본문·YAML(card_data)과 아래 필드만 저장하며, Hub API 응답 전체가 아니다.
                                   (1-5에서 정한 "API의 pipeline_tag·library_name·tags 보관 + 카드 우선 대체 규칙"은 아직 구현 안 함)
  ChunkMetadata  model_documents   근거 조각(본문 조각 + 요약 조각)마다 붙는 메타데이터
  ModelMetadata model_metadata    모델 1개의 항목 메타데이터 (8-6). 조건 기반 탐색의 필터 필드
  CacheMetadata  answer_cache      답변 캐시 1건의 메타데이터 (질문은 documents, 임베딩은 질문 임베딩)

필드는 "어떤 기능이 그 필드를 쓰는가"에서 거꾸로 정했다 (1-5 결정: 최소 필드로 시작, 기능이 필요할 때 추가).
"""
from typing import Literal, NotRequired, TypedDict


class ModelDocument(TypedDict):
    model_id: str                 # HF 모델 id "조직/이름". 조각 id·검색 범위(where)·캐시 키·raw 파일 이름의 기준
    title: str                    # 출처 표시 제목 (요구사항 2). 지금은 model_id와 같음
    source_url: str               # 근거 링크 (요구사항 2). 답변 출처에 그대로 표시
    source_type: Literal["hf"]    # 출처 종류. 6-3 파일 업로드 때 "upload" 추가 예정
    fetched_at: str               # 수집 시각 ISO 8601 UTC. 원본 수정 시각과 다름 (변경 감지는 sha로)
    sha: NotRequired[str]         # HF 저장소 버전 (6-2). 없으면 6-2 이전 자료 → refresh가 재수집
    card_data: dict               # 카드 YAML(license·language·base_model 등). 요약 조각 재료. 조각 메타데이터에는 안 넣음
    text: str                     # 카드 본문(YAML 제외). 조각으로 나눠 임베딩


# 원본에만 있고 조각 메타데이터에는 넣지 않는 필드 (본문·YAML은 크고, 조각 text·요약 조각으로 이미 들어감)
DOCUMENT_ONLY_FIELDS = ("text", "card_data")


class ChunkMetadata(TypedDict):
    model_id: str
    title: str
    source_url: str
    source_type: Literal["hf"]
    fetched_at: str
    sha: NotRequired[str]                     # is_current(6-2): 모든 조각이 현재 sha여야 갱신 완료
    chunk_index: int                          # 본문 조각 순서 0,1,2…, 요약 조각은 -1
    chunk_type: Literal["body", "summary"]    # summary: card_data로 만든 요약 (모델마다 1개, id "{model_id}::summary")


# 항목 메타데이터 컬렉션(8-6)의 필터 필드 ↔ card_data 키. 값은 목록으로 정규화해 "|"로 이어 저장한다
# (Chroma 메타데이터 값은 str·int·float·bool만, None·목록 불가). 없으면 ""
METADATA_FILTER_FIELDS = {
    "license": "license",
    "pipeline_tag": "pipeline_tag",
    "library_name": "library_name",
    "languages": "language",
    "base_model": "base_model",
}


class ModelMetadata(TypedDict):
    model_id: str
    title: str
    source_url: str
    source_type: Literal["hf"]
    fetched_at: str
    sha: NotRequired[str]   # 조각(model_documents)의 sha와 같아야 탐색에 쓴다 (갱신이 덜 끝난 모델 제외)
    license: str            # 아래 5개: 조건 탐색 필터. "a|b" 또는 ""
    pipeline_tag: str
    library_name: str
    languages: str
    base_model: str


class CacheMetadata(TypedDict):
    model_key: str        # 질문한 모델 집합 "a|b" (정렬). 모델 이름 없는 질문은 "". 캐시 조회 where 조건
    source_models: str    # 답변이 실제로 인용한 모델 "a|b". 근거 문서가 바뀌면 이 캐시를 지운다 (6-2)
    answer: str           # 근거 검증(6-1)을 통과한 답변
    sources: str          # 출처 목록 JSON 문자열 [{nos, title, url, model_id}]. Chroma 메타데이터에 dict 목록 불가
    created_at: str       # 저장 시각 ISO 8601 UTC. CACHE_MAX_AGE_DAYS 기간 만료
    mode: NotRequired[Literal["qa", "compare"]]   # qa: 질의응답 / compare: 모델 비교표. 없으면 이 필드 이전 캐시(조회에 안 걸림)


def missing_fields(record: dict, schema: type) -> list[str]:
    """ 꼭 있어야 하는 필드 중 빠진 것. 빈 리스트면 통과.
        ⚠️ 키가 있는지만 본다. 값이 비었는지·타입이 맞는지는 검사하지 않는다. """
    return [field for field in schema.__required_keys__ if field not in record]


def check_document(doc: dict) -> None:
    """ 저장 직전 검사. 필드가 빠진 문서는 조각으로 만들지 않는다 (출처 없는 근거가 생기지 않게) """
    missing = missing_fields(doc, ModelDocument)
    if missing:
        raise ValueError(f"{doc.get('model_id', '?')}: 필드 없음 {missing}")
