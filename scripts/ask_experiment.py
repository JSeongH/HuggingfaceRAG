import time
from huggingfacerag.rag.generator import answer



QUESTIONS = [
    # A. DB에 있고 명확한 질문
    "whisper-large-v3는 몇 개의 언어를 지원해?",
    # B. 같은 질문을 영어로
    "How many languages does Whisper Large V3 support?",
    # C. 분야는 같지만 DB에 없는 것
    "whisper-large-v3는 basemodel이 뭐야?",
    # D. 전혀 관계없는 질문
    "deepseek와 비교해서 whisper는 어떤 장점이 있어?",
    # ⭐ 라이선스 질문
    "gpt-oss-20b의 라이선스는 뭐야?",
    "gpt-oss-20b와 gpt-oss-120b의 차이를 알려줘.",
]

for q in QUESTIONS:
    start = time.perf_counter()
    result = answer(q)
    elapsed = time.perf_counter() - start

    print(f"\n[질문] {q}  ({elapsed:.1f}초)")
    print(result["answer"])
    for s in result["sources"]:
        nos = "".join(f"[{n}]" for n in s["nos"])
        print(f"   {nos} {s['title']}  {s['url']}")