import time
from huggingfacerag.rag.generator import answer



QUESTIONS = [
    # 4-2에서 저장됨 → 출처가 Meta-Llama-3-*여야 함 (Llama-3.2 아님)
    "Llama 3의 라이선스는 뭐야?",
    # 4-2에서 함께 저장됨 → 외부 수집 없이 답
    "Llama 3.1의 라이선스는 뭐야?",
    # 처음 보는 모델 → 1회차는 외부 수집(느림), 2회차는 내부에서 바로
    "Mistral-7B는 어떤 언어를 지원해?",
    # 기존 openai 문서
    "whisper-large-v3는 몇 개의 언어를 지원해?",
    # 모델이 두 개인 비교 질문 (검색어는 하나만 뽑힘 → 한계 확인용)
    "gpt-oss-20b와 gpt-oss-120b의 차이를 알려줘.",
    # 모델 질문이 아님 → 거절, Hub 검색 없음
    "오늘 서울 날씨는?",
]

for q in QUESTIONS:
    start = time.perf_counter()
    try:
        result = answer(q)
    except Exception as e:
        # API 서버 지연 등으로 한 질문이 실패해도 나머지 질문은 계속
        print(f"\n[질문] {q}  ❌ {type(e).__name__}: {e}")
        continue
    elapsed = time.perf_counter() - start

    print(f"\n[질문] {q}  ({elapsed:.1f}초)")
    print(result["answer"])
    for s in result["sources"]:
        nos = "".join(f"[{n}]" for n in s["nos"])
        print(f"   {nos} {s['title']}  {s['url']}")
    collected = result["collected"]
    if collected:
        print(f"   외부 수집: 추가 {len(collected['added'])} / 건너뜀 {len(collected['skipped'])} / 실패 {len(collected['failed'])}")