import os
from pathlib import Path
from dotenv import load_dotenv

# 경로
# config.py 파일을 옮기지 말것. 옮긴다면 parents[2] 수정할것.
# config.py -> <root>/src/huggingfacerag/config.py -> parents[2] = <root>
ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
UPLOAD_DIR = DATA_DIR / "uploads"
VECTORDB_DIR = DATA_DIR / "vectordb"

load_dotenv(ROOT_DIR / ".env")


# ---------- OpenAI 호환 API ----------
LLM_API_KEY = os.getenv("LLM_API_KEY")
LLM_BASE_URL = "https://api.openai.com/v1"
if not LLM_API_KEY:
    raise RuntimeError("LLM_API_KEY가 없습니다. .env 파일을 확인해주세요.")

# ---------- Model ----------
CHAT_MODEL = "gpt-5-nano"
EMBEDDING_MODEL = "text-embedding-3-small"
# 긴 답변의 경우 최대 32.2초 + 여유시간해서 1분
CHAT_TIMEOUT = 60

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

# ---------- Retrieval ----------
# 요약 조각 추가 후 질문 12개 실험 (1등 거리, scripts/search_experiment.py):
#   답 있음 0.338~0.543 / 답 없음 0.579~0.905 → 틈이 0.036으로 좁음
# 한국어 질문이 영어보다 멂 (라이선스: 영어 0.388, 한국어 0.472)
# 잘못 통과(틀린 답 + 근거)가 놓침보다 나쁨. 놓친 질문은 4단계 외부 검색으로 넘어감
#   → 답 없음 쪽 여유(0.079)를 남기는 0.50. 120b 파라미터 질문(0.543)은 놓침
MAX_DISTANCE = 0.50
# 정답 조각이 모두 3등 안에 있었음. 조각당 최대 1000자라 많을수록 답변이 느려짐
TOP_K = 5