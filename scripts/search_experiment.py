from huggingfacerag.search.retriever import search
from huggingfacerag import config


# (질문, 답 있음 여부) — 답 있음: DB 문서에 답이 들어 있는 질문
QUESTIONS = [
    # 답 있음 · 한국어
    ("gpt-oss-20b의 라이선스는 뭐야?", True),
    ("whisper-large-v3는 몇 개의 언어를 지원해?", True),
    ("clip-vit-large-patch14는 어떤 작업에 쓰여?", True),
    ("gpt-oss-120b는 파라미터가 몇 개야?", True),
    # 답 있음 · 영어
    ("What is the license of gpt-oss-20b?", True),
    ("How many languages does Whisper Large V3 support?", True),
    # 답 없음 · 같은 분야 (HF 모델이지만 openai 조직이 아님)
    ("Llama 3의 라이선스는 뭐야?", False),
    ("BERT는 레이어가 몇 개야?", False),
    ("Qwen2.5-7B는 어떤 언어를 지원해?", False),
    ("Stable Diffusion은 어떤 해상도로 이미지를 만들어?", False),
    # 답 없음 · 무관
    ("오늘 서울 날씨는?", False),
    ("김치찌개 끓이는 법 알려줘", False),
]

rows = []
for q, has_answer in QUESTIONS:
    top = search(q, k=1)[0]
    rows.append((has_answer, top["distance"], top["metadata"]["model_id"], q))

print(f"현재 MAX_DISTANCE = {config.MAX_DISTANCE}\n")
for has_answer, distance, model_id, q in sorted(rows, key=lambda r:r[1]):
    label = "답 있음" if has_answer else "답 없음"
    passed = "통과" if distance <= config.MAX_DISTANCE else "거절"
    print(f"{distance:.3f} | {label} | {passed} | {model_id:<35} | {q}")

answer_max = max(d for has_answer, d, _, _ in rows if has_answer)
no_answer_min = min(d for has_answer, d, _, _ in rows if not has_answer)
print(f"\n답 있음 최대: {answer_max:.3f}")
print(f"답 없음 최소: {no_answer_min:.3f}")
print("→ 겹치지 않음: 두 값 사이에서 고르기" if answer_max < no_answer_min else "→ 겹침: 어느 실패를 감수할지 판단 필요")