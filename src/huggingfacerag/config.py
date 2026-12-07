import os
from pathlib import Path
from dotenv import load_dotenv

from huggingfacerag.errors import MissingKeyError

# 경로
# config.py 파일을 옮기지 말것. 옮긴다면 parents[2] 수정할것.
# config.py -> <root>/src/huggingfacerag/config.py -> parents[2] = <root>
ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
UPLOAD_DIR = DATA_DIR / "uploads"
VECTORDB_DIR = DATA_DIR / "vectordb"

load_dotenv(ROOT_DIR / ".env")


# ---------- LLM API (OpenAI 호환) ----------
# 키와 주소는 .env에서 읽는다. 주소를 비워 두면 OpenAI 공식 API를 쓴다 (OpenAI 호환 게이트웨이면 그 주소를 넣는다)
LLM_API_KEY = os.getenv("LLM_API_KEY")
LLM_BASE_URL = os.getenv("LLM_BASE_URL") or "https://api.openai.com/v1"
if not LLM_API_KEY:
    # RuntimeError의 하위 클래스라 scripts/check_setup.py의 except RuntimeError도 그대로 잡는다
    raise MissingKeyError("LLM_API_KEY가 없습니다. .env 파일을 확인해주세요.")

# ---------- Model ----------
# 기존 gpt-5-nano는 추론 모델이며 temperature을 지원하지 않아 적합하지 않다고 판단
# 추론 단계가 없는 gpt-4.1 설정
# 임베딩 모델도 기존 small(1536차원) -> large(3072차원)로 업그레이드
# 임베딩 모델을 바꾸면 컬렉션 삭제 후 재저장 + MAX_DISTANCE 재측정 필요 (차원이 고정됨)
CHAT_MODEL = "gpt-4.1"
CHAT_TEMPERATURE = 0
EMBEDDING_MODEL = "text-embedding-3-large"
# gpt-4.1 측정(measure_latency.py, 각 3회): 짧은 질문 0.7~2.2초, 긴 답변 3.5~4.0초
# API 서버 지연으로 튈 때 최대 21.4초 → 여유 포함 30초
CHAT_TIMEOUT = 30
# large 측정: 보통 0.8~1.0초, API 서버 지연으로 튈 때 최대 18.9초 → 여유 포함 30초
EMBEDDING_TIMEOUT = 30

# ---------- HuggingFace ----------
HF_ORG = "openai"
HF_BASE_URL = "https://huggingface.co/"

# ---------- Chunk ----------
# whisper 카드(20,916자) 실험: 300 → 102개(맥락 부족), 1000 → 27개, 3000 → 8개(주제 섞임)
# 임시값. 2-3 검색 실험 후 확정
CHUNK_SIZE = 1000
CHUNK_OVERLAP = CHUNK_SIZE // 10

# ---------- Vector DB ----------
COLLECTION_NAME = "model_documents"
# 5단계 답변 캐시. 근거 문서(model_documents)와 섞이지 않게 따로 둔다
CACHE_COLLECTION_NAME = "answer_cache"
# 8-6 항목 메타데이터 컬렉션: 모델 1개 = 문서 1개, license·작업 종류 등을 필드로 (조건 탐색 필터용)
METADATA_COLLECTION_NAME = "model_metadata"

# ---------- Explore (조건 기반 탐색, 8-6 ) ----------
# 실험(scripts/explore_experiment.py 1부)에서 비교한 벡터 검색 후보 수. 벡터 검색은 판정에 쓰지 않는다(기록용)
EXPLORE_RECALL_COUNTS = [10, 20, 30, 40]
# 코드 판정을 통과한 모델이 이보다 많으면 선별·표시하지 않고 "조건을 좁혀 달라"고 안내 (too_many)
# 실험(2부, 2회): 후보 1·5·11·12·20·44개 모두 LLM 선별이 정답을 100% 남김, 0.8~1.6초 → 정확도 문제가 아님
# 화면 카드 수로 정한 정책값(2026-10-23 사용자 결정): 20개 = 2열 카드 10줄
EXPLORE_CANDIDATES = 20

# ---------- Retrieval ----------
# large 기준 질문 12개 (1등 거리, scripts/check_models.py):
#   답 있음 0.300~0.565 / 답 없음 0.597~0.886
# 잘못 통과(틀린 답 + 근거)가 놓침보다 나쁨. 놓친 질문은 4단계 외부 검색으로 넘어감
#   → 0.50: 답 있음 5/6 통과, 답 없음 쪽 여유 0.097 (small 때 0.079보다 넓음)
# 놓치는 120b 파라미터 질문(0.565)은 1등이 safeguard-120b(다른 모델)라 통과시키면 오답
MAX_DISTANCE = 0.50
# 질문한 모델로 범위를 좁힌 검색(answer()의 model_ids)용. 이름 필터가 "다른 모델"을 이미 막는다
# 4-4 실험(scripts/scoped_distance_experiment.py, 질문 12개): 답 있음 0.324~0.626 / 답 없음 0.461~0.536
#   → 같은 모델 안에서는 거리로 "답이 있는가"를 가를 수 없음(완전히 겹침)
#   → 답 있음을 모두 통과시키는 값(최대 0.626 + 여유)으로 두고, 답 없음은 답변 단계(규칙 3 + 인용 확인)가 거절
SCOPED_MAX_DISTANCE = 0.65
# 정답 조각이 모두 3등 안에 있었음. 조각당 최대 1000자라 많을수록 답변이 느려짐
TOP_K = 5
# 중복 제거 전에 넉넉하게 가져올 후보 수. 양자화판(AWQ·GPTQ·GGUF)은 원본과 본문이 거의 같아
# Qwen2.5-7B 질문에서 상위 8개가 전부 7개 변형의 같은 소개 문단이었음 (4-4)
# 10·20·30개로 시험해 중복 제거 후 상위 5개가 같았음 → 여유를 둔 TOP_K의 3배
RETRIEVE_CANDIDATES = TOP_K * 3

# ---------- Answer Cache ----------
# 질문끼리 거리만 보면 위험: 20b↔120b 라이선스 0.058이 바꿔 말한 질문(0.072~0.188)보다 가까움
# → "질문한 모델 집합이 같을 때"만 캐시를 비교하고, 그 안에서 거리로 거른다 (scripts/cache_experiment.py)
# 모델이 같은 쌍: 맞혀야 함 최대 0.188 (한↔영) / 놓쳐야 함 0.356 (라이선스↔파라미터) → 가운데 임시값
CACHE_THRESHOLD = 0.25
# sha 변경 감지(scripts/refresh_models.py)가 주된 만료 장치. 이건 refresh를 한동안 안 돌렸을 때의 안전망
# 사용자 결정(정책 값, 2026-10-23): 7일. 정책 공고가 분기마다 바뀌는 점을 고려
CACHE_MAX_AGE_DAYS = 7

# ---------- External Search ----------
# ① 전체 검색 상위 N개 (조직 무관)
# 4-1 실험: 4~5등은 양자화(AWQ, NVFP4)·파생 모델이나 다른 용도 모델(safety-checker)
#   → 근거 가치가 낮고 후보마다 수집 시간이 늘어남
EXTERNAL_SEARCH_LIMIT = 3
# ② 1등 모델의 조직(공식 조직) 안에서 이름에 검색어가 들어간 다른 버전들의 상한
# 4-2 실험: Llama-3·Qwen2.5-7B 모두 이름 맞는 모델(4개·7개)이 20개 안에 들어옴
# 늘려도 추가되는 건 다른 버전(❌). 모델당 약 3.2초 → 첫 질문 약 65초, 2회차 1.4초
EXTERNAL_FAMILY_LIMIT = 20