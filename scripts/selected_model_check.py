"""
화면에서 모델을 고른 경우의 answer() 확인. 실제 DB·LLM을 쓴다.
  uv run python scripts/selected_model_check.py
⚠️ 11번은 실제 답변 캐시에 답을 저장한다(정상 사용과 같음). 실험용으로 만든 가짜 캐시 1건(v3)은 끝에 지운다.
"""
import hashlib

import huggingfacerag.rag.generator as generator
from huggingfacerag.rag import cache
from huggingfacerag.store.vectordb import get_cache_collection

MODEL_A, MODEL_B = "openai/gpt-oss-20b", "openai/whisper-large-v3"
NO_MODEL = "x/not-indexed"   # 저장된 적 없는 모델 (요약 조각 없음)
results = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'} | {name}" + (f" ({detail})" if detail else ""))


def titles(result: dict) -> list[str]:
    return [s["title"] for s in result["sources"]]


# 11. 같은 질문을 모델 A·B에서 → 서로 덮어쓰지 않고, A로 다시 물으면 A 답 재사용
q = "라이선스는 뭐야?"
ra = generator.answer(q, model_id=MODEL_A)
rb = generator.answer(q, model_id=MODEL_B)
ra2 = generator.answer(q, model_id=MODEL_A)
keys = {m["model_key"] for m, d in zip(get_cache_collection().get(include=["metadatas", "documents"])["metadatas"],
                                       get_cache_collection().get(include=["documents"])["documents"]) if d == q}
check("11 같은 질문 A·B 캐시 분리·A 재사용",
      titles(ra) == [MODEL_A] and titles(rb) == [MODEL_B] and ra2["cached"] and titles(ra2) == [MODEL_A] and {MODEL_A, MODEL_B} <= keys,
      f"A {titles(ra)} / B {titles(rb)} / A 다시 cached={ra2['cached']} / 캐시 키 {sorted(keys)}")

# 12. 요약 조각 없는 모델 → LLM 호출·캐시 저장 없이 거절
llm_calls = []
real_chat = generator.get_chat_model
generator.get_chat_model = lambda: llm_calls.append(1) or real_chat()
before = get_cache_collection().count()
r = generator.answer("이 모델의 라이선스는?", model_id=NO_MODEL)
check("12 요약 없는 모델 → LLM 호출 0·캐시 저장 0·거절",
      r["sources"] == [] and not llm_calls and get_cache_collection().count() == before, f"LLM 호출 {len(llm_calls)}")

# v3. 요약 없는 모델인데 캐시에 같은 질문이 있어도 → 캐시가 아니라 거절
fake_q = "요약 없는 모델의 캐시 우회 시험"
cache.save(fake_q, [NO_MODEL], {"answer": "가짜 캐시 답[1]", "sources": [{"nos": [1], "title": NO_MODEL, "url": "u", "model_id": NO_MODEL}]})
r = generator.answer(fake_q, model_id=NO_MODEL)
check("v3 요약 없는 모델은 캐시보다 먼저 거절", not r["cached"] and r["sources"] == [] and not llm_calls)
# 이 실험이 만든 가짜 캐시 1건만 지운다 (cache.save와 같은 규칙으로 id를 계산)
fake_ids = [hashlib.sha256(f"{cache.model_key([NO_MODEL])}\n{fake_q}".encode("utf-8")).hexdigest()]
get_cache_collection().delete(ids=fake_ids)
generator.get_chat_model = real_chat

# 13. 검색 결과 0개여도 선택한 모델의 요약 조각으로 답한다 (항상 포함)
#    캐시를 잠시 끈다: 켜 두면 두 번째 실행부터 캐시가 답해 "검색 0개" 경로를 시험하지 못한다
real_retrieve, real_lookup, real_save = generator.retrieve, cache.lookup, cache.save
generator.retrieve = lambda question, model_ids=None: []
cache.lookup, cache.save = (lambda question, model_ids: None), (lambda question, model_ids, result: None)
r = generator.answer("이 모델은 어떤 작업에 쓰여?", model_id=MODEL_B)
generator.retrieve, cache.lookup, cache.save = real_retrieve, real_lookup, real_save
check("13 검색 0개 + 요약 → 요약 근거로 답", titles(r) == [MODEL_B] and not r["cached"], f"{r['answer'][:40]!r}")

print(f"\n결과: {sum(results)}/{len(results)} PASS (가짜 캐시 {len(fake_ids)}건 정리)")
