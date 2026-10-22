from huggingfacerag.search.retriever import search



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
]

for q in QUESTIONS:
    print(f"\n[질문] {q}")
    for hit in search(q, k=5):
        meta = hit["metadata"]
        preview = hit["text"][:60].replace("\n", " ")
        print(f"{hit["distance"]:.3f} {meta["model_id"]}::{meta["chunk_index"]} | {preview}")


from huggingfacerag.search.retriever import retrieve

print("\n===== retrieve (MAX_DISTANCE 적용) =====")
for q in QUESTIONS:
    print(f"{len(retrieve(q))}개 | {q}")