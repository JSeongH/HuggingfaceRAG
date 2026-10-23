"""
조건 기반 모델 탐색 기준값 실험.
  1부 (임베딩만): 요약 조각 벡터 검색 상위 N개에 정답 모델이 몇 개 들어오는가 → 벡터 검색만으로는 "조건에 맞는 전부"를 못 모음
  2부 (LLM): 코드 판정을 통과한 후보 수별로 선별 LLM이 몇 개를 남기는가·시간 → EXPLORE_CANDIDATES 결정
정답은 data/raw의 card_data에서 규칙으로 계산한다.
  uv run python scripts/explore_experiment.py          # 1부 + 2부
  uv run python scripts/explore_experiment.py --recall # 1부만
"""
import json
import sys
import time

from huggingfacerag import config
from huggingfacerag.llm import get_embeddings
from huggingfacerag.rag import explore
from huggingfacerag.store.vectordb import get_collection

# (조건 문장, 정답 규칙)
RECALL_CONDITIONS = [
    ("MIT 라이선스인 음성 인식 모델", lambda c: c.get("license") == "mit" and c.get("pipeline_tag") == "automatic-speech-recognition"),
    ("apache-2.0 라이선스의 음성 인식 모델", lambda c: c.get("license") == "apache-2.0" and c.get("pipeline_tag") == "automatic-speech-recognition"),
    ("apache-2.0 라이선스의 텍스트 생성 모델", lambda c: c.get("license") == "apache-2.0" and c.get("pipeline_tag") == "text-generation"),
    ("이미지와 텍스트를 함께 입력받는 모델", lambda c: c.get("pipeline_tag") == "image-text-to-text"),
    ("Llama 3.2 라이선스 모델", lambda c: c.get("license") == "llama3.2"),
    ("토큰 분류 모델", lambda c: c.get("pipeline_tag") == "token-classification"),
]
# 2부: 해석은 건너뛰고(정해진 조건) 선별만 잰다
SELECT_CONDITIONS = [
    ("MIT 라이선스인 음성 인식 모델", [{"field": "license", "op": "any", "values": ["mit"]},
                                {"field": "pipeline_tag", "op": "any", "values": ["automatic-speech-recognition"]}]),
    ("이미지와 텍스트를 함께 입력받는 모델", [{"field": "pipeline_tag", "op": "any", "values": ["image-text-to-text"]}]),
    ("apache-2.0 라이선스의 음성 인식 모델", [{"field": "license", "op": "any", "values": ["apache-2.0"]},
                                     {"field": "pipeline_tag", "op": "any", "values": ["automatic-speech-recognition"]}]),
    ("Llama 3.2 라이선스 모델", [{"field": "license", "op": "any", "values": ["llama3.2"]}]),
    ("apache-2.0 라이선스의 텍스트 생성 모델", [{"field": "license", "op": "any", "values": ["apache-2.0"]},
                                      {"field": "pipeline_tag", "op": "any", "values": ["text-generation"]}]),
    ("텍스트 생성 모델", [{"field": "pipeline_tag", "op": "any", "values": ["text-generation"]}]),
]


def truth(rule) -> set[str]:
    found = set()
    for path in config.RAW_DIR.glob("*.json"):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if rule(doc["card_data"]):
            found.add(doc["model_id"])
    return found


def candidates(condition: str, n: int) -> list[str]:
    result = get_collection().query(
        query_embeddings=[get_embeddings().embed_query(condition)],
        n_results=n,
        where={"chunk_type": "summary"},
        include=["metadatas"],
    )
    return [m["model_id"] for m in result["metadatas"][0]]


def recall_part() -> None:
    counts = config.EXPLORE_RECALL_COUNTS
    print("[1부] 조건 | 정답 수 | " + " | ".join(f"후보 {n}개" for n in counts))
    for condition, rule in RECALL_CONDITIONS:
        answer = truth(rule)
        ranked = candidates(condition, max(counts))
        print(f"{condition} | {len(answer)} | " + " | ".join(f"{len(answer & set(ranked[:n]))}/{len(answer)}" for n in counts))


def select_part() -> None:
    models, stale = explore.load_models()
    print(f"\n[2부] 탐색 대상 {len(models)}개 (갱신 미완료 제외 {stale}) — 후보 = 코드 판정 통과(전부 정답)")
    print("조건 | 후보 수 | LLM이 남긴 수 | 시간")
    for condition, conds in SELECT_CONDITIONS:
        passed = explore.rank(condition, [m for m in models if all(explore.matches(m, c) for c in conds)])
        start = time.perf_counter()
        picked = explore.select(condition, passed)
        print(f"{condition} | {len(passed)} | {len(picked)} | {time.perf_counter() - start:.1f}초")


def main() -> None:
    recall_part()
    if "--recall" not in sys.argv:
        select_part()


if __name__ == "__main__":
    main()
