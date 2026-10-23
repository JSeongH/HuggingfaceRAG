from huggingfacerag.llm import get_chat_model
from huggingfacerag.rag.generator import SYSTEM_PROMPT, build_context, scope_model_ids
from huggingfacerag.rag.verify import verify
from huggingfacerag.search.external import extract_model_keywords
from huggingfacerag.search.retriever import retrieve


# 4-4에서 정답으로 확인된 질문들 → 이상적으로는 문제 0개여야 함 (나오면 오탐)
# 캐시를 거치지 않으려고 answer() 대신 검색·생성을 직접 부른다
QUESTIONS = [
    "gpt-oss-20b와 gpt-oss-120b의 차이를 알려줘.",
    "gpt-oss-120b는 파라미터가 몇 개야?",
    "whisper-large-v3는 몇 시간의 데이터로 학습했어?",
    "Llama 3의 컨텍스트 길이는?",
    "Mistral-7B는 Llama 2 13B보다 성능이 좋아?",
]

total = 0
for q in QUESTIONS:
    hits = retrieve(q, model_ids=scope_model_ids(extract_model_keywords(q)))
    text = get_chat_model().invoke([
        ("system", SYSTEM_PROMPT),
        ("human", f"[문서]\n{build_context(hits)}\n\n[질문]\n{q}"),
    ]).content
    issues = verify(text, hits)
    total += len(issues)
    print(f"\n[질문] {q} → 문제 {len(issues)}개")
    print("   답변:", text.replace("\n", " ")[:200])
    for i in issues:
        print(f"   ⚠️ {i['problem']} | {i['sentence'][:90]}")

print(f"\n정답 {len(QUESTIONS)}개에서 나온 문제(오탐) 합계: {total}개")
