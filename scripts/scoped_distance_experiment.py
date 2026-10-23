from huggingfacerag import config
from huggingfacerag.rag.generator import matched_model_ids
from huggingfacerag.search.retriever import search


# 질문한 모델로 범위를 좁힌 검색(answer()와 같은 경로)에서 1등 거리를 잰다.
# 이름 필터가 "다른 모델" 위험을 막으므로, 여기서는 "답이 들어 있는가"만 가른다.
# (질문, 검색어 목록, 답 있음 여부) — 검색어는 LLM 대신 직접 넣어 결과를 고정한다
# 라벨은 data/raw 원본 카드에서 확인 (2026-10-23)
QUESTIONS = [
    # 답 있음
    ("gpt-oss-20b와 gpt-oss-120b의 차이를 알려줘.", ["gpt-oss-20b", "gpt-oss-120b"], True),  # "two flavors" 문단
    ("gpt-oss-120b는 파라미터가 몇 개야?", ["gpt-oss-120b"], True),                          # 117B parameters
    ("gpt-oss-120b는 어떤 GPU에서 돌아가?", ["gpt-oss-120b"], True),                         # single 80GB GPU
    ("whisper-large-v3는 몇 시간의 데이터로 학습했어?", ["whisper-large-v3"], True),           # 1 million hours
    ("Llama 3의 컨텍스트 길이는?", ["Llama-3"], True),                                        # 8k
    ("Qwen2.5-7B는 몇 토큰까지 입력할 수 있어?", ["Qwen2.5-7B"], True),                        # 131,072 tokens
    ("Mistral-7B는 Llama 2 13B보다 성능이 좋아?", ["Mistral-7B"], True),                      # outperforms Llama 2 13B
    ("Mistral-7B는 몇 개 언어를 지원해?", ["Mistral-7B"], True),                              # card_data.language ['en'] → 요약 조각
    # 답 없음 · 같은 모델의 카드에 없는 내용
    ("gpt-oss-20b 학습에 GPU 시간이 얼마나 들었어?", ["gpt-oss-20b"], False),
    ("whisper-large-v3는 사용료가 얼마야?", ["whisper-large-v3"], False),
    ("Llama 3의 학습 데이터 중 한국어 비율은?", ["Llama-3"], False),
    ("Qwen2.5-7B 학습 비용은 얼마야?", ["Qwen2.5-7B"], False),                                 # 카드에 비용·가격 없음
]

rows = []
for q, keywords, has_answer in QUESTIONS:
    model_ids = list(dict.fromkeys(m for k in keywords for m in matched_model_ids(k)))
    top = search(q, k=1, model_ids=model_ids)[0]
    meta = top["metadata"]
    rows.append((has_answer, top["distance"], f"{meta['model_id']}::{meta['chunk_index']}", q))

print(f"현재 MAX_DISTANCE = {config.MAX_DISTANCE} (전체 검색 기준)\n")
for has_answer, distance, chunk, q in sorted(rows, key=lambda r: r[1]):
    label = "답 있음" if has_answer else "답 없음"
    print(f"{distance:.3f} | {label} | {chunk:<45} | {q}")

answer_max = max(d for has_answer, d, _, _ in rows if has_answer)
no_answer_min = min(d for has_answer, d, _, _ in rows if not has_answer)
print(f"\n답 있음 최대: {answer_max:.3f}")
print(f"답 없음 최소: {no_answer_min:.3f}")
print("→ 겹치지 않음: 두 값 사이에서 고르기" if answer_max < no_answer_min else "→ 겹침: 거리만으로는 가를 수 없음 (답변 단계의 인용 확인에 맡길지 판단)")
