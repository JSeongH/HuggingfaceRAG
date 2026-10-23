"""
조건 기반 모델 탐색·항목 메타데이터 컬렉션(8-6) 확인.
  uv run python scripts/explore_check.py          # 규칙(가짜 LLM·DB) + 수집 복구 + 실제 탐색(LLM)
  uv run python scripts/explore_check.py --rules  # 규칙만 (DB·LLM 안 씀)
정답은 data/raw의 card_data에서 같은 정규화 규칙(chunker.field_values)으로 계산한다.
⚠️ 수집 복구 확인은 실험용 가짜 모델 1개("x/explore-check")를 실제 DB에 저장했다가 끝에 지운다.
"""
import json
import sys
import time

from huggingfacerag import config
from huggingfacerag.ingest.chunker import field_values
from huggingfacerag.rag import explore
from huggingfacerag.schema import METADATA_FILTER_FIELDS

results = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'} | {name}" + (f" ({detail})" if detail else ""))


def fake_model(model_id: str, **values) -> dict:
    meta = {"title": model_id, "source_url": f"u/{model_id}", "sha": "s",
            **{f: "|".join(values.get(f, [])) for f in METADATA_FILTER_FIELDS}}
    return {"model_id": model_id, "text": f"{model_id} license {meta['license']}", "metadata": meta,
            "values": {f: set(values.get(f, [])) for f in METADATA_FILTER_FIELDS}}


class Script:
    """ ask_json을 대신해 정해진 응답을 차례로 돌려준다. Exception이면 던진다 """
    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def __call__(self, system_prompt, human):
        self.calls.append(system_prompt)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


MIT_ASR = [{"field": "license", "op": "any", "values": ["mit"]},
           {"field": "pipeline_tag", "op": "any", "values": ["automatic-speech-recognition"]}]
SAME = {"same": True, "missing": [], "wrong": []}


def run_fake(models: list[dict], *responses) -> dict:
    explore.load_models = lambda: (models, 0)
    explore.rank = lambda condition, ms: ms
    explore.ask_json = Script(*responses)
    return explore.find_models("조건")


def rules() -> None:
    real = (explore.load_models, explore.rank, explore.ask_json)
    one = fake_model("a/one", license=["mit"])
    many = fake_model("a/many", languages=["en", "ko"])
    empty = fake_model("a/empty")
    table = []
    for model in (one, many, empty):
        for op in explore.OPS:
            field, values = ("license", ["mit"]) if model is one else ("languages", ["en", "ko"])
            table.append(explore.matches(model, {"field": field, "op": op, "values": values}))
    # 단일값 mit: any T, all T, none F / 복수값 en|ko에 en·ko: any T, all T, none F / 누락: 모두 F
    expected = [True, True, False, True, True, False, False, False, False]
    partial = explore.matches(fake_model("a/en", languages=["en"]), {"field": "languages", "op": "all", "values": ["en", "ko"]})
    check("R1 판정 표: 단일·복수·누락 × any/all/none, all은 전부 있어야", table == expected and partial is False, f"{table}")

    conds, unsupported = explore.normalize_conditions({"conditions": [
        {"field": "license", "op": "any", "values": ["MIT "]},
        {"field": "size", "op": "any", "values": ["7b"]},
        {"field": "license", "op": "most", "values": ["mit"]},
        {"field": "license", "op": "any", "values": []}], "unsupported": ["가벼운"]})
    check("R2 지원 안 하는 필드·op·빈 값 → unsupported로 옮김(버리지 않음), 값 정규화",
          conds == [{"field": "license", "op": "any", "values": ["mit"]}] and len(unsupported) == 4 and "가벼운" in unsupported,
          f"{conds} / {unsupported}")

    fenced = explore.parse_json('```json\n{"selected": [1]}\n```')
    try:
        explore.parse_json("JSON 아님")
        bad = False
    except ValueError:
        bad = True
    check("R3 코드 블록 표시 벗김·JSON 아니면 ValueError", fenced == {"selected": [1]} and bad)

    models = [fake_model("a/mit-asr", license=["mit"], pipeline_tag=["automatic-speech-recognition"]),
              fake_model("a/apache-asr", license=["apache-2.0"], pipeline_tag=["automatic-speech-recognition"]),
              fake_model("a/nolicense", pipeline_tag=["automatic-speech-recognition"])]

    r = run_fake(models, {"conditions": MIT_ASR[:1], "unsupported": ["메모리 16GB 이하"]})
    check("R4 확인할 수 없는 조건 → unsupported·결과 없음·확인 단계 안 부름",
          r["status"] == "unsupported" and not r["models"] and len(explore.ask_json.calls) == 1, f"{r['unsupported']}")

    r = run_fake(models, {"conditions": [], "unsupported": []})
    check("R5 빈 해석 → unsupported", r["status"] == "unsupported" and r["unsupported"] == ["조건"])

    r = run_fake(models, {"conditions": MIT_ASR[:1], "unsupported": []}, {"same": False, "missing": ["음성 인식"], "wrong": []})
    check("R6 해석 확인에서 빠진 조건 → unsupported", r["status"] == "unsupported" and r["unsupported"] == ["음성 인식"])

    r = run_fake(models, {"conditions": MIT_ASR[:1], "unsupported": []}, {"same": True, "missing": [], "wrong": ["라이선스가 mit 중 하나다"]})
    check("R6b same=true여도 wrong이 있으면 unsupported", r["status"] == "unsupported")

    r = run_fake(models, {"conditions": MIT_ASR, "unsupported": []}, SAME, {"selected": [0, 2, "1", True, 1.0]})
    check("R7 선별 번호가 범위 밖·문자열·bool·실수뿐 → unverified(없음이 아님)", r["status"] == "unverified" and r["matched"] == 1)

    r = run_fake(models, {"conditions": MIT_ASR, "unsupported": []}, SAME, {"selected": []})
    check("R8 후보가 있는데 선별이 빈 목록 → unverified", r["status"] == "unverified" and not r["models"])

    lie = "상업적 이용에 제한이 없고 성능이 가장 좋습니다"
    r = run_fake(models, {"conditions": MIT_ASR, "unsupported": []}, SAME, {"selected": [1, 1], "reason": lie})
    card = r["models"][0] if r["models"] else {}
    check("R9 이유는 코드가 확인한 값으로, LLM 문장은 화면에 안 나감·중복 번호 1개로",
          r["status"] == "ok" and len(r["models"]) == 1 and card.get("model_id") == "a/mit-asr"
          and card.get("reason") == "라이선스: mit · 작업 종류: automatic-speech-recognition [1]" and lie not in json.dumps(r, ensure_ascii=False),
          f"{card}")

    r = run_fake(models, {"conditions": [{"field": "license", "op": "none", "values": ["mit"]}], "unsupported": []}, SAME, {"selected": [1]})
    check("R10 none은 값이 있는 모델만(누락 모델은 '아니다'를 확인 못 함)",
          [m["model_id"] for m in r["models"]] == ["a/apache-asr"] and r["matched"] == 1, f"{r['models']}")

    r = run_fake(models, {"conditions": [{"field": "license", "op": "any", "values": ["gpl-3.0"]}], "unsupported": []}, SAME)
    check("R11 목록에 없는 값 → none, 정보 없는 모델 수 함께", r["status"] == "none" and r["unknown"] == 1, f"{r['unknown']}")

    cap = config.EXPLORE_CANDIDATES
    same_license = lambda n: [fake_model(f"b/{i}", license=["mit"]) for i in range(n)]
    lic = {"conditions": [{"field": "license", "op": "any", "values": ["mit"]}], "unsupported": []}
    at_cap = run_fake(same_license(cap), lic, SAME, {"selected": list(range(1, cap + 1))})
    over = run_fake(same_license(cap + 1), lic, SAME)
    check(f"R12 상한 경계: {cap}개 → ok {cap}장, {cap + 1}개 → too_many·결과 없음·선별 안 부름",
          at_cap["status"] == "ok" and len(at_cap["models"]) == cap and over["status"] == "too_many"
          and not over["models"] and len(explore.ask_json.calls) == 2)

    r = run_fake(models, ValueError("JSON 아님"))
    check("R13 해석 JSON 실패 → failed·결과 없음", r["status"] == "failed" and not r["models"])

    # R14 갱신 미완료(두 컬렉션 sha 다름·한쪽만 있음)는 탐색에서 뺀다 — load_models를 가짜 컬렉션으로
    class Fake:
        def __init__(self, got):
            self.got = got

        def get(self, **kwargs):
            return self.got
    real_get = (explore.get_collection, explore.get_metadata_collection)
    explore.get_collection = lambda: Fake({"metadatas": [{"model_id": "a", "sha": "1"}, {"model_id": "b", "sha": "2"},
                                                         {"model_id": "c", "sha": "3"}]})
    explore.get_metadata_collection = lambda: Fake({"ids": ["a", "b", "d"], "documents": ["ta", "tb", "td"],
                                                    "metadatas": [{"sha": "1"}, {"sha": "old"}, {"sha": "4"}]})
    explore.load_models = real[0]
    ms, stale = explore.load_models()
    explore.get_collection, explore.get_metadata_collection = real_get
    check("R14 sha 다름·한쪽만 있는 모델 제외", [m["model_id"] for m in ms] == ["a"] and stale == 3, f"{[m['model_id'] for m in ms]}, {stale}")
    explore.load_models, explore.rank, explore.ask_json = real


def truth(rule) -> set[str]:
    found = set()
    for path in config.RAW_DIR.glob("*.json"):
        doc = json.loads(path.read_text(encoding="utf-8"))
        values = {f: set(field_values(doc["card_data"], key)) for f, key in METADATA_FILTER_FIELDS.items()}
        if rule(values):
            found.add(doc["model_id"])
    return found


def recovery() -> None:
    """ 조각 저장 뒤 메타데이터 저장 실패 → is_indexed False → 같은 모델 재수집으로 복구 (Codex 회차 1 상1) """
    import huggingfacerag.ingest.collector as collector
    import huggingfacerag.ingest.indexer as indexer
    from huggingfacerag.store.vectordb import get_collection, get_metadata_collection

    source = json.loads(next(config.RAW_DIR.glob("*.json")).read_text(encoding="utf-8"))
    fake_id = "x/explore-check"
    doc = {**source, "model_id": fake_id, "title": fake_id, "source_url": f"{config.HF_BASE_URL}{fake_id}"}
    real = (collector.fetch_model_card, collector.save_raw, indexer.index_metadata)
    collector.fetch_model_card = lambda model_id, sha=None: doc
    collector.save_raw = lambda d: None   # raw 파일은 만들지 않는다

    def fail(d):
        raise RuntimeError("주입된 메타데이터 저장 실패")
    indexer.index_metadata = fail
    try:
        first = collector.collect_models([fake_id])
        after_fail = collector.is_indexed(fake_id)
        indexer.index_metadata = real[2]
        second = collector.collect_models([fake_id])
        recovered = collector.is_indexed(fake_id)
        check("C1 메타데이터 저장 실패 → is_indexed False → 재수집으로 복구",
              fake_id in first["failed"] and not after_fail and second["added"] == [fake_id] and recovered,
              f"1차 {list(first['failed'])}, 실패 뒤 {after_fail}, 2차 {second}, 복구 {recovered}")
    finally:
        collector.fetch_model_card, collector.save_raw, indexer.index_metadata = real
        get_collection().delete(where={"model_id": fake_id})
        get_metadata_collection().delete(ids=[fake_id])
    left = get_collection().get(where={"model_id": fake_id})["ids"] + get_metadata_collection().get(ids=[fake_id])["ids"]
    check("C3 실험용 모델 정리", not left)


def refresh_condition() -> None:
    """ refresh.is_current의 메타데이터 sha 조건만 따로 시험한다 (Codex 회차 4). DB에 쓰지 않는다.
        실제 저장 모델 1개로 정상 True를 먼저 확인 → 메타데이터 컬렉션만 가짜로(sha 다름·없음) False → 되돌리면 True """
    import huggingfacerag.ingest.refresh as refresh

    model_id = sorted(m["model_id"] for m in explore.load_models()[0])[0]
    sha = refresh.raw_sha(model_id)
    before = refresh.is_current(model_id, sha)

    class Fake:
        def __init__(self, got):
            self.got = got

        def get(self, **kwargs):
            return self.got
    real_get = refresh.get_metadata_collection
    refresh.get_metadata_collection = lambda: Fake({"ids": [model_id], "metadatas": [{"sha": "old"}]})
    old = refresh.is_current(model_id, sha)
    refresh.get_metadata_collection = lambda: Fake({"ids": [], "metadatas": []})
    missing = refresh.is_current(model_id, sha)
    refresh.get_metadata_collection = real_get
    after = refresh.is_current(model_id, sha)
    check("C2 is_current: 정상 True → 메타데이터 sha만 다름 False·없음 False → 되돌리면 True",
          before and not old and not missing and after, f"{model_id}: {before}/{old}/{missing}/{after}")


def real() -> None:
    cap = config.EXPLORE_CANDIDATES
    asr = "automatic-speech-recognition"
    cases = [
        ("MIT 라이선스인 음성 인식 모델", lambda v: "mit" in v["license"] and asr in v["pipeline_tag"]),
        ("apache-2.0 라이선스의 음성 인식 모델", lambda v: "apache-2.0" in v["license"] and asr in v["pipeline_tag"]),
        ("Llama 3.2 라이선스 모델", lambda v: "llama3.2" in v["license"]),
        ("이미지와 텍스트를 입력으로 받아 텍스트를 만드는 모델", lambda v: "image-text-to-text" in v["pipeline_tag"]),
        ("토큰 분류 모델", lambda v: "token-classification" in v["pipeline_tag"]),
        ("MIT 라이선스가 아닌 음성 인식 모델", lambda v: v["license"] and "mit" not in v["license"] and asr in v["pipeline_tag"]),
        ("영어와 한국어를 모두 지원하는 모델", lambda v: {"en", "ko"} <= v["languages"]),
        ("apache-2.0 라이선스 모델", lambda v: "apache-2.0" in v["license"]),
        # 아래 셋은 해석 확인 프롬프트의 예시에 없는 표현 (예시에 맞춘 것이 아닌지 확인)
        ("transformers 라이브러리를 쓰는 음성 인식 모델", lambda v: "transformers" in v["library_name"] and asr in v["pipeline_tag"]),
        ("openai/whisper-large-v3를 기반으로 만든 모델", lambda v: "openai/whisper-large-v3" in v["base_model"]),
        ("일본어를 지원하는 음성 인식 모델", lambda v: "ja" in v["languages"] and asr in v["pipeline_tag"]),
    ]
    for condition, rule in cases:
        answer = truth(rule)
        start = time.perf_counter()
        r = explore.find_models(condition)
        seconds = time.perf_counter() - start
        got = {m["model_id"] for m in r["models"]}
        if len(answer) <= cap:
            ok = r["status"] == "ok" and got and got <= answer
        else:
            ok = r["status"] == "too_many" and not got
        check(f"실제 '{condition}' (정답 {len(answer)})", ok,
              f"{r['status']}, 결과 {len(got)}, 정답 아님 {len(got - answer)}, 재현율 {len(got & answer)}/{len(answer)}, "
              f"해석 {r['described']}, {seconds:.1f}초")

    for condition, status in [("GPL 라이선스 모델", "none"), ("가벼운 모델", "unsupported"), ("날씨를 알려주는 모델", "unsupported")]:
        r = explore.find_models(condition)
        check(f"실제 '{condition}' → {status}", r["status"] == status and not r["models"],
              f"{r['status']}, 해석 {r['described']}, 확인 불가 {r['unsupported']}, 정보 없음 {r['unknown']}")

    # 해석 누락·반전 주입 → 확인 단계(실제 LLM)가 잡는가 / 올바른 해석은 통과시키는가(오탐)
    real_ask = explore.ask_json
    injected = [
        ("MIT 라이선스이면서 메모리 16GB 이하인 모델", {"conditions": MIT_ASR[:1], "unsupported": []}),
        ("MIT 라이선스가 아닌 음성 인식 모델", {"conditions": MIT_ASR, "unsupported": []}),
        ("MIT 라이선스인 음성 인식 모델", {"conditions": MIT_ASR[:1], "unsupported": []}),
        ("영어와 한국어를 모두 지원하는 모델", {"conditions": [{"field": "languages", "op": "any", "values": ["en", "ko"]}],
                                   "unsupported": []}),   # "모두" → "하나라도"
        ("transformers 라이브러리를 쓰는 음성 인식 모델",
         {"conditions": [{"field": "library_name", "op": "any", "values": ["transformers"]}], "unsupported": []}),
    ]
    for condition, extraction in injected:
        first = [True]

        def ask(system_prompt, human, extraction=extraction):
            if first[0]:
                first[0] = False
                return extraction
            return real_ask(system_prompt, human)
        explore.ask_json = ask
        r = explore.find_models(condition)
        check(f"주입: '{condition}' ← {[explore.describe(c) for c in extraction['conditions']]} → 확인 단계가 잡음",
              r["status"] == "unsupported" and not r["models"], f"{r['status']}, {r['unsupported']}")
    explore.ask_json = real_ask


def main() -> None:
    rules()
    if "--rules" not in sys.argv:
        recovery()
        refresh_condition()
        real()
    print(f"\n결과: {sum(results)}/{len(results)} PASS")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
