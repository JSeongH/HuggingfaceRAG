"""
챗·임베딩 모델을 바꾼 뒤 한 번에 점검한다.
  uv run python scripts/check_models.py            # 설정·temperature·차원 점검 + 검색 거리 실험
  uv run python scripts/check_models.py --reindex  # 차원이 다르면 컬렉션을 지우고 다시 저장
  uv run python scripts/check_models.py --full     # + 키워드 실험, 응답 시간 (DB를 바꾸지 않는 것만)
"""
import subprocess
import sys
from pathlib import Path

import chromadb

from huggingfacerag import config
from huggingfacerag.llm import get_chat_model, get_embeddings
from huggingfacerag.store.vectordb import get_collection


SCRIPTS_DIR = Path(__file__).resolve().parent

# 실패한 스크립트 이름을 모아 마지막에 보여 준다 (중간 에러가 긴 출력에 묻히지 않게)
failed_scripts = []


def run_script(name: str) -> bool:
    print(f"\n===== {name} =====", flush=True)
    ok = subprocess.run([sys.executable, str(SCRIPTS_DIR / name)]).returncode == 0
    if not ok:
        failed_scripts.append(name)
    return ok


def check_temperature() -> bool:
    """ config의 temperature가 LangChain을 거친 뒤에도 남아 있는지 확인한다. """
    applied = get_chat_model().temperature
    if applied != config.CHAT_TEMPERATURE:
        print(f"❌ temperature: config {config.CHAT_TEMPERATURE} → 실제 {applied}")
        print("   LangChain이 지웠을 수 있음 (gpt-5 계열은 validate_temperature가 삭제)")
        return False
    print(f"✅ temperature {applied} 적용됨 ({config.CHAT_MODEL})")
    return True


def check_dimension() -> bool:
    """ 저장된 벡터와 지금 임베딩 모델의 차원이 같은지 확인한다. """
    query_dim = len(get_embeddings().embed_query("dimension check"))
    stored = get_collection().get(limit=1, include=["embeddings"])["embeddings"]
    if len(stored) == 0:
        print("⚠️ 컬렉션이 비어 있음 → scripts/index_raw.py 실행 필요")
        return False

    stored_dim = len(stored[0])
    if stored_dim != query_dim:
        print(f"❌ 차원 불일치: 컬렉션 {stored_dim} / {config.EMBEDDING_MODEL} {query_dim}")
        print("   → --reindex로 다시 저장한 뒤 MAX_DISTANCE 재측정")
        return False
    print(f"✅ 임베딩 차원 {query_dim} 일치 ({config.EMBEDDING_MODEL}, {get_collection().count()}개)")
    return True


def reindex() -> None:
    """ 컬렉션을 지우고 data/raw 원본으로 다시 저장한다. """
    chromadb.PersistentClient(path=str(config.VECTORDB_DIR)).delete_collection(config.COLLECTION_NAME)
    get_collection.cache_clear()   # 지운 컬렉션 객체를 기억하고 있으므로 비운다
    run_script("index_raw.py")


def main():
    if not run_script("check_setup.py"):
        sys.exit(1)

    print("\n===== 모델 설정 점검 =====")
    temperature_ok = check_temperature()
    dimension_ok = check_dimension()

    if not dimension_ok:
        if "--reindex" not in sys.argv:
            sys.exit(1)            # 차원이 다르면 검색 실험이 에러로 끝나므로 여기서 멈춤
        reindex()

    run_script("search_experiment.py")
    print("\n👉 '답 있음 최대'와 '답 없음 최소'를 보고 MAX_DISTANCE를 다시 정할 것")

    if "--full" in sys.argv:
        # 확인만 하는 스크립트만 돌린다. ask_experiment.py는 answer()가 외부 수집(DB 저장)을 할 수 있어 제외
        run_script("external_experiment.py")
        run_script("measure_latency.py")
        print("\n👉 measure_latency 결과로 CHAT_TIMEOUT / EMBEDDING_TIMEOUT 주석 갱신")
        print("👉 답변 품질은 scripts/ask_experiment.py로 따로 확인 (처음 보는 모델 질문은 외부 수집이 일어남)")

    print("\n===== 결과 =====")
    if failed_scripts:
        print(f"❌ 실패한 스크립트: {', '.join(failed_scripts)} (위 출력에서 Traceback 확인)")
    if not temperature_ok:
        print("❌ temperature가 적용되지 않음")
    if failed_scripts or not temperature_ok:
        sys.exit(1)
    print("✅ 모든 점검 통과")


if __name__ == "__main__":
    main()
