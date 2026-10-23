"""
두 모델 비교표 확인.
  uv run python scripts/compare_check.py          # 표 검사 규칙(1~14) + 실제 비교
  uv run python scripts/compare_check.py --rules  # 표 검사 규칙만 (DB·LLM 안 씀)
⚠️ 실제 비교는 실제 DB·LLM을 쓰고 결과를 비교 캐시(mode=compare)에 저장한다(정상 사용과 같음).
   첫 비교를 시험하려고 이 실험이 비교할 쌍의 비교 캐시만 먼저 지운다.
"""
import sys
import time

A, B, C = "org/model-a", "org/model-b", "org/model-c"
results = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'} | {name}" + (f" ({detail})" if detail else ""))


def hit(text: str, model_id: str) -> dict:
    return {"text": text, "metadata": {"model_id": model_id, "title": model_id, "source_url": f"u/{model_id}",
                                       "chunk_type": "summary"}}


def table(header: str, *rows: str) -> str:
    return "\n".join([header, "|---|---|---|", *rows])


def rules() -> None:
    from huggingfacerag.rag.verify import UNVERIFIED_CELL, remove_sentences, split_sentences, verify, verify_table

    hits = [hit("license: apache-2.0, params 20B", A), hit("license: mit, params 120B", B)]
    head = f"| 항목 | {A} | {B} |"

    text, issues = verify_table(table(head, "| 라이선스 | apache-2.0 [1] | mit [2] |"), hits, [A, B])
    check("1 정상 칸만 → 그대로", not issues and "apache-2.0 [1]" in text and "mit [2]" in text)

    text, issues = verify_table(table(head, "| 라이선스 | apache-2.0 | mit [2] |"), hits, [A, B])
    check("2 번호 없는 칸만 '확인되지 않음'", f"| 라이선스 | {UNVERIFIED_CELL} | mit [2] |" in text and len(issues) == 1, f"{issues}")

    text, issues = verify_table(table(head, "| 라이선스 | mit [2] | mit [2] |"), hits, [A, B])
    check("3 다른 모델 근거 칸 → '확인되지 않음'", f"| 라이선스 | {UNVERIFIED_CELL} | mit [2] |" in text
          and issues[0]["problem"] == "다른 모델의 근거", f"{issues}")

    text, issues = verify_table(table(head, "| 지원 언어 | 문서에 없음 | 문서에 없음 |"), hits, [A, B])
    check("4 '문서에 없음' 칸 유지", not issues and text.count("문서에 없음") == 2)

    text, issues = verify_table(table(head, "| 크기 | 99B [1] | 120B [2] |"), hits, [A, B])
    check("5 출처에 없는 숫자 칸", f"| 크기 | {UNVERIFIED_CELL} | 120B [2] |" in text and "99" in issues[0]["problem"], f"{issues}")

    text, issues = verify_table(table(head, "| 라이선스 | apache-2.0 [1] | mit [2] |"), hits, [A, B])
    check("6 머리행·구분선은 검사 안 함", head in text and "|---|---|---|" in text and not issues)

    qa = "| 모델 | 라이선스 |\n|---|---|\n| a | apache-2.0 |\n| b | mit [2] |"
    text, issues = verify_table(qa, hits)
    check("7 질의응답 표도 칸 검사(모델 확인 없음)", f"| a | {UNVERIFIED_CELL} |" in text and len(issues) == 1, f"{issues}")

    mixed = table(head, "| 라이선스 | apache-2.0 [1] | mit [2] |") + "\n\n두 모델은 라이선스가 다릅니다.\n크기는 20B입니다[1]."
    text, issues = verify_table(mixed, hits, [A, B])
    sentence_issues = verify(text, hits)
    check("8 표 + 문장: 표 칸은 표 검사, 문장은 문장 검사", not issues and [i["sentence"] for i in sentence_issues]
          == ["두 모델은 라이선스가 다릅니다."], f"{sentence_issues}")

    check("9 머리 역전 → 거절", verify_table(table(f"| 항목 | {B} | {A} |", "| 라이선스 | mit [2] | apache-2.0 [1] |"),
                                       hits, [A, B]) is None)
    check("10 다른 모델명 머리 → 거절", verify_table(table(f"| 항목 | {A} | {C} |", "| 라이선스 | apache-2.0 [1] | mit [2] |"),
                                            hits, [A, B]) is None)
    check("11 열 누락·열 추가 → 거절",
          verify_table(f"| 항목 | {A} |\n|---|---|\n| 라이선스 | apache-2.0 [1] |", hits, [A, B]) is None
          and verify_table(f"| 항목 | {A} | {B} | 비고 |\n|---|---|---|---|\n| 라이선스 | apache-2.0 [1] | mit [2] | x |",
                           hits, [A, B]) is None)

    text, issues = verify_table(table(head, "| 라이선스 | apache-2.0 [1] |", "| 크기 | 20B [1] | 120B [2] |"), hits, [A, B])
    check("12 칸 수가 다른 행만 제거", "| 라이선스 | apache-2.0 [1] |" not in text and "| 크기 | 20B [1] | 120B [2] |" in text
          and issues[0]["problem"] == "칸 수가 머리행과 다름", f"{issues}")

    two = table(head, "| 라이선스 | apache-2.0 [1] | mit [2] |") + "\n\n" + table(head, "| 크기 | 20B [1] | 120B [2] |")
    check("13 표 0개·2개 → 거절", verify_table("표 없이 답합니다[1].", hits, [A, B]) is None
          and verify_table(two, hits, [A, B]) is None)

    text, issues = verify_table(table(f"| 항목 | `{A}` | **{B}** |", "| 라이선스 | apache-2.0 [1] | mit [2] |"), hits, [A, B])
    check("14 머리 칸의 백틱·굵게는 정상으로 인정", not issues and "mit [2]" in text)

    # 15·16. 실제 비교(2회차)에서 나온 "~다. [2][7]" — 마침표 뒤 공백 + 인용 번호
    spaced = ["크기는 20B와 120B로 다릅니다. [1][2]", "크기는 20B와 120B로 다릅니다.  [1][2]", "크기는 20B와 120B로 다릅니다 [1][2]."]
    check("15 '~다. [n]'·공백 둘·'~다 [n].' 모두 한 문장으로 보고 통과",
          all(split_sentences(s) == [s] and verify(s, hits) == [] for s in spaced), f"{[split_sentences(s) for s in spaced]}")
    left = remove_sentences("표\n\n근거 없는 문장입니다. [1][2]\n끝", [{"sentence": "근거 없는 문장입니다."}])
    check("16 문장을 빼고 인용 번호만 남은 줄도 지움", "[1]" not in left and left.splitlines() == ["표", "", "끝"], f"{left!r}")

    # 17. 앞 문장의 인용을 다음 문장이 빌려 쓰지 못한다 (Codex 회차 4)
    borrow = "크기는 20B입니다. [1] 상업적 이용이 가능합니다."
    check("17 인용 빌려 쓰기 차단", split_sentences(borrow) == ["크기는 20B입니다. [1]", "상업적 이용이 가능합니다."]
          and [i["sentence"] for i in verify(borrow, hits)] == ["상업적 이용이 가능합니다."], f"{split_sentences(borrow)}")

    # 18·19. 구분선 없는 표 줄(정상 표 뒤에 붙은 단독 행)은 표 검사·문장 검사 어느 쪽도 건너뛰지 못한다 (Codex 회차 4)
    for no, orphan in [(18, "| 크기 | 999B [1] | 120B [2] |"), (19, "| 비고 | 999B로 큽니다. [1] | 작습니다. [2] |")]:
        answer = table(head, "| 라이선스 | apache-2.0 [1] | mit [2] |") + "\n\n" + orphan
        text, table_issues = verify_table(answer, hits, [A, B])
        sentence_issues = verify(text, hits)
        cleaned = remove_sentences(text, sentence_issues)
        check(f"{no} 표 밖 단독 표 줄 → 빼냄", "999" not in cleaned and "mit [2]" in cleaned
              and [i["problem"] for i in sentence_issues] == ["검사할 수 없는 표 줄"], f"{sentence_issues}")


def real() -> None:
    import huggingfacerag.rag.generator as generator
    from huggingfacerag.rag import cache
    from huggingfacerag.rag.verify import (CITATION, TABLE_NOT_IN_DOCS, UNVERIFIED_CELL, cited_numbers, is_table_line,
                                           table_cells)
    from huggingfacerag.store.vectordb import get_cache_collection

    pairs = [("openai/gpt-oss-20b", "openai/gpt-oss-120b"),
             ("openai/whisper-large-v3", "openai/whisper-large-v3-turbo"),
             ("meta-llama/Llama-3.1-8B", "Qwen/Qwen2.5-7B")]
    for a, b in pairs:
        pair = sorted([a, b])
        question = generator.COMPARE_QUESTION.format(a=pair[0], b=pair[1])
        get_cache_collection().delete(ids=[cache.cache_id(question, pair, "compare")])   # 첫 비교를 시험하려고

        start = time.perf_counter()
        r = generator.compare_models(a, b)
        seconds = time.perf_counter() - start
        models = {s["model_id"] for s in r["sources"]}
        lines = r["answer"].splitlines()
        rows = [table_cells(line) for line in lines if is_table_line(line)][2:]
        # 칸은 인용 번호가 있거나 "문서에 없음"/"확인되지 않음"이어야 하고, 인용 번호만 남은 줄이 없어야 한다
        cells_ok = all(cited_numbers(c) or c in (TABLE_NOT_IN_DOCS, UNVERIFIED_CELL) for row in rows for c in row[1:])
        orphan_citations = [line for line in lines if line.strip() and not CITATION.sub("", line).strip(" .")]
        check(f"실제 {a.split('/')[1]} vs {b.split('/')[1]}: 정해진 6행·칸 근거·두 모델 출처·남은 번호 없음",
              bool(r["sources"]) and models == set(pair) and [row[0] for row in rows] == list(generator.COMPARE_ROWS)
              and all(len(row) == 3 for row in rows) and cells_ok and not orphan_citations,
              f"{seconds:.1f}초, 행 {[row[0] for row in rows]}, 확인되지 않음 칸 {r['answer'].count(UNVERIFIED_CELL)}, "
              f"검증 제외 {r['removed']}, 출처 {sorted(models)}, 남은 번호 줄 {orphan_citations}")
        print(r["answer"], "\n")

        start = time.perf_counter()
        r2 = generator.compare_models(b, a)   # 역순 쌍 → 같은 캐시
        check("  역순 쌍 → 캐시 적중", r2["cached"] and r2["answer"] == r["answer"], f"{time.perf_counter() - start:.1f}초")

    calls = []
    real_chat = generator.get_chat_model
    generator.get_chat_model = lambda: calls.append(1) or real_chat()
    r = generator.compare_models("openai/gpt-oss-20b", "x/not-indexed")
    generator.get_chat_model = real_chat
    check("요약 없는 모델이 끼면 LLM 없이 거절", r["sources"] == [] and not r["cached"] and not calls)

    # 질의응답 캐시와 비교 캐시는 같은 문구·같은 모델 집합이어도 섞이지 않는다
    pair = sorted(pairs[0])
    question = generator.COMPARE_QUESTION.format(a=pair[0], b=pair[1])
    check("비교 캐시는 질의응답 조회에 안 걸림", cache.lookup(question, pair) is None
          and cache.lookup(question, pair, mode="compare") is not None)


rules()
if "--rules" not in sys.argv:
    real()
print(f"\n결과: {sum(results)}/{len(results)} PASS")
sys.exit(0 if all(results) else 1)
