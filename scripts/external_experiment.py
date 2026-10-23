import time

from huggingfacerag.search.external import extract_model_keyword, search_hub_models



QUESTIONS = [
    # 모델 질문 (내부 DB에 없음)
    "Llama 3의 라이선스는 뭐야?",
    "Qwen2.5-7B는 어떤 언어를 지원해?",
    "BERT는 레이어가 몇 개야?",
    "Stable Diffusion은 어떤 해상도로 이미지를 만들어?",
    # 무관한 질문 → None이어야 함
    "오늘 서울 날씨는?",
    "김치찌개 끓이는 법 알려줘",
]

for q in QUESTIONS:
    start = time.perf_counter()
    keyword = extract_model_keyword(q)
    elapsed = time.perf_counter() - start

    ids = search_hub_models(keyword) if keyword else []
    print(f"{elapsed:4.1f}초 | {q}")
    print(f"       검색어: {keyword!r} → {ids}")