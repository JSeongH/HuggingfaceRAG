import sys
import time

# LLM_API_KEY가 없으면 config import 단계에서 RuntimeError가 난다 (config.py의 fail-fast).
# 그래서 키 검사는 여기서 import 에러를 잡는 것으로 대신한다.
try:
    from huggingfacerag import config
    from huggingfacerag.llm import get_chat_model, get_embeddings
except RuntimeError as e:
    print(f"❌ 설정 오류 : {e}")
    sys.exit(1)

print("✅ 설정 로드 (LLM_API_KEY 포함)")


# 없으면 안 되는 폴더 → ❌
REQUIRED_DIRS = [
    config.ROOT_DIR,
]

# 처음 저장할 때 만들어지는 폴더 → 없어도 ⚠️만 표시
CREATED_LATER_DIRS = [
    config.DATA_DIR,
    config.RAW_DIR,
    config.UPLOAD_DIR,
    config.VECTORDB_DIR,
]

# 확인용 질문은 짧은 답이 나오게 (긴 답은 30초 이상 걸림)
CHECK_PROMPT = "안녕?"


# 필요한 폴더들이 존재하는지 확인
def check_paths() -> bool:
    ok = True
    for folder in REQUIRED_DIRS:
        if folder.exists():
            print(f"✅ {folder.name} 폴더")
        else:
            print(f"❌ {folder.name} 폴더")
            ok = False

    for folder in CREATED_LATER_DIRS:
        if folder.exists():
            print(f"✅ {folder.name} 폴더")
        else:
            # 여기서는 ok를 바꾸지 않는다
            print(f"⚠️ {folder.name} 폴더 없음 (처음 저장할 때 만들어짐)")
    return ok


def check_chat() -> bool:
    try:
        start = time.perf_counter()
        answer = get_chat_model().invoke(CHECK_PROMPT).content
        elapsed = time.perf_counter() - start
        print(f"✅ 채팅 ....... {elapsed:.1f}초")
        return True
    except Exception as e:
        print(f"❌ 채팅 실패 : {type(e).__name__} : {e}")
        return False


def check_embedding() -> bool:
    try:
        start = time.perf_counter()
        answer = get_embeddings().embed_query(CHECK_PROMPT)
        elapsed = time.perf_counter() - start
        print(f"✅ 임베딩 {len(answer)} 차원 ....... {elapsed:.1f}초")
        return True
    except Exception as e:
        print(f"❌ 임베딩 실패 : {type(e).__name__} : {e}")
        return False


def main():
    results = [check_paths(), check_chat(), check_embedding()]
    if all(results):
        print("✅ 1단계 정상")
    else:
        print("❌ 1단계에 문제가 있습니다")
        sys.exit(1)


if __name__ == "__main__":
    main()
