import math

from huggingfacerag.llm import get_embeddings


# (질문 A, 질문 B, 캐시가 맞혀야 하는가)
PAIRS = [
    # 맞혀야 함: 같은 뜻을 다르게 말한 질문
    ("gpt-oss-20b의 라이선스는 뭐야?", "gpt-oss-20b 라이선스 알려줘", True),
    ("whisper-large-v3는 몇 개의 언어를 지원해?", "whisper large v3 지원 언어 수는?", True),
    ("Qwen2.5-7B는 어떤 언어를 지원해?", "Qwen2.5-7B 지원 언어 알려줘", True),
    ("Llama 3의 라이선스는 뭐야?", "What is the license of Llama 3?", True),
    # 놓쳐야 함: 모델·버전·주제만 살짝 다른 질문 (맞히면 틀린 답 + 출처)
    ("Llama 3의 라이선스는 뭐야?", "Llama 3.1의 라이선스는 뭐야?", False),
    ("gpt-oss-20b의 라이선스는 뭐야?", "gpt-oss-120b의 라이선스는 뭐야?", False),
    ("whisper-large-v3는 몇 개의 언어를 지원해?", "whisper-large-v3-turbo는 몇 개의 언어를 지원해?", False),
    ("gpt-oss-20b의 라이선스는 뭐야?", "gpt-oss-20b는 파라미터가 몇 개야?", False),
]


def distance(a: list[float], b: list[float]) -> float:
    """ 코사인 거리 = 1 - 코사인 유사도 (Chroma와 같은 기준, 작을수록 비슷) """
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return 1 - dot / norm


rows = []
for a, b, should_hit in PAIRS:
    va, vb = get_embeddings().embed_documents([a, b])
    rows.append((should_hit, distance(va, vb), a, b))

for should_hit, d, a, b in sorted(rows, key=lambda r: r[1]):
    label = "맞혀야 함" if should_hit else "놓쳐야 함"
    print(f"{d:.3f} | {label} | {a}  ↔  {b}")

hit_max = max(d for s, d, _, _ in rows if s)
miss_min = min(d for s, d, _, _ in rows if not s)
print(f"\n맞혀야 함 최대: {hit_max:.3f} / 놓쳐야 함 최소: {miss_min:.3f}")
print("→ 겹치지 않음: 두 값 사이에서 고르기" if hit_max < miss_min else "→ 겹침: 거리만으로는 캐시를 안전하게 쓸 수 없음")


# 2단계: answer()와 같은 방식으로 "질문한 모델 집합이 같은가"를 함께 본다 (LLM으로 이름 추출)
from huggingfacerag import config
from huggingfacerag.rag.generator import scope_model_ids
from huggingfacerag.search.external import extract_model_keywords

print(f"\n===== 모델 집합이 같을 때만 비교 (CACHE_THRESHOLD = {config.CACHE_THRESHOLD}) =====")
same_rows = []
for should_hit, d, a, b in sorted(rows, key=lambda r: r[1]):
    same = scope_model_ids(extract_model_keywords(a)) == scope_model_ids(extract_model_keywords(b))
    hit = same and d <= config.CACHE_THRESHOLD
    ok = "✅" if hit == should_hit else "❌"
    print(f"{ok} {d:.3f} | 모델 같음={same} | 캐시 {'맞힘' if hit else '놓침'} | {a}  ↔  {b}")
    if same:
        same_rows.append((should_hit, d))
same_hit_max = max(d for s, d in same_rows if s)
same_miss = [d for s, d in same_rows if not s]
print(f"\n모델 같은 쌍: 맞혀야 함 최대 {same_hit_max:.3f} / 놓쳐야 함 최소 {min(same_miss):.3f}" if same_miss else "")
