"""
6-2 만료 처리 실험. 임시 폴더의 DB·raw에서만 돌려 실제 data/를 건드리지 않는다.
HF 호출(model_info, 카드 받기)은 가짜로 바꾸고, 임베딩만 실제로 부른다.
  uv run python scripts/refresh_experiment.py
"""
import json
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from huggingfacerag import config

TMP = Path(tempfile.mkdtemp(prefix="refresh_exp_"))
config.VECTORDB_DIR = TMP / "vectordb"
config.RAW_DIR = TMP / "raw"

from huggingfacerag.ingest import indexer, loaders, refresh   # noqa: E402 (경로를 바꾼 뒤 import)
from huggingfacerag.rag import cache                         # noqa: E402
from huggingfacerag.store import vectordb                    # noqa: E402

vectordb.get_collection.cache_clear()
vectordb.get_cache_collection.cache_clear()

LONG = "\n\n".join(f"Section {i}. " + "This model card paragraph explains details. " * 20 for i in range(4))
SHORT = "A short model card."
CURRENT = {}   # 가짜 HF: model_id → 현재 sha
TEXT = {}      # 가짜 HF: model_id → 현재 본문
results = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'} | {name}" + (f" ({detail})" if detail else ""))


def make_doc(model_id: str, text: str, sha: str | None) -> dict:
    doc = {"model_id": model_id, "title": model_id, "source_url": f"https://huggingface.co/{model_id}",
           "source_type": "hf", "fetched_at": datetime.now(timezone.utc).isoformat(),
           "card_data": {"license": "mit"}, "text": text}
    if sha is not None:
        doc["sha"] = sha
    return doc


class FakeApi:
    def model_info(self, model_id):
        return SimpleNamespace(sha=CURRENT[model_id])


def fake_fetch(model_id, sha=None):
    return make_doc(model_id, TEXT[model_id], sha or CURRENT[model_id])


refresh.HfApi = FakeApi
refresh.fetch_model_card = fake_fetch


def chunks_of(model_id: str) -> dict:
    return vectordb.get_collection().get(where={"model_id": model_id}, include=["metadatas"])


def shas_of(model_id: str) -> set:
    return {m.get("sha") for m in chunks_of(model_id)["metadatas"]}


def store(model_id: str, text: str, sha: str | None) -> int:
    """ 미리 저장해 두기 (DB + raw) """
    doc = make_doc(model_id, text, sha)
    indexer.index_document(doc)
    loaders.save_raw(doc)
    return len(chunks_of(model_id)["ids"])


class FailingCollection:
    """ 진짜 컬렉션을 감싸 지정한 메서드만 예외를 낸다 (실패 주입용) """
    def __init__(self, real, fail: str):
        self.real, self.fail = real, fail

    def __getattr__(self, name):
        if name == self.fail:
            def boom(*args, **kwargs):
                raise RuntimeError(f"주입된 {name} 실패")
            return boom
        return getattr(self.real, name)


def with_failing_collection(fail: str):
    real = vectordb.get_collection()
    indexer.get_collection = lambda: FailingCollection(real, fail)
    return lambda: setattr(indexer, "get_collection", vectordb.get_collection)


print(f"임시 폴더: {TMP}\n")

# 1. 조각 수 감소 → 옛 조각이 남지 않는다
n_long = store("t/shrink", LONG, "s1")
indexer.index_document(make_doc("t/shrink", SHORT, "s1"))
ids = chunks_of("t/shrink")["ids"]
check("1 조각 수 감소 시 옛 조각 삭제", n_long > 2 and len(ids) == 2, f"{n_long}개 → {len(ids)}개")

# 2. upsert 실패 → 옛 조각·옛 sha·옛 raw 그대로, 다음 실행에서 갱신
n_old = store("t/upsert", LONG, "s1")
CURRENT["t/upsert"], TEXT["t/upsert"] = "s2", SHORT
restore = with_failing_collection("upsert")
r = refresh.refresh_models(["t/upsert"])
restore()
kept = len(chunks_of("t/upsert")["ids"]) == n_old and shas_of("t/upsert") == {"s1"} and refresh.raw_sha("t/upsert") == "s1"
r2 = refresh.refresh_models(["t/upsert"])
check("2 upsert 실패 시 옛 데이터 보존 → 다음 실행 갱신",
      "t/upsert" in r["failed"] and kept and r2["updated"] == ["t/upsert"] and shas_of("t/upsert") == {"s2"})

# 3. sha 기록 없는 문서 → 갱신, 그다음엔 그대로
store("t/nosha", SHORT, None)
CURRENT["t/nosha"], TEXT["t/nosha"] = "s1", SHORT
r1 = refresh.refresh_models(["t/nosha"])
r2 = refresh.refresh_models(["t/nosha"])
check("3 sha 없는 문서 갱신 후 unchanged", r1["updated"] == ["t/nosha"] and r2["unchanged"] == ["t/nosha"])

# 4. 캐시 무효화: 전체 검색 캐시(출처로), 다른 모델 캐시는 유지, 옛 형식 캐시는 보수적으로 삭제
def src(model_id):
    return [{"nos": [1], "title": model_id, "url": f"u/{model_id}", "model_id": model_id}]
cache.save("전체 검색 질문", None, {"answer": "a", "sources": src("t/x")})
cache.save("다른 모델 질문", ["t/y"], {"answer": "b", "sources": src("t/y")})
vectordb.get_cache_collection().upsert(ids=["legacy"], embeddings=[[0.1] * 3072], documents=["옛 질문"],
                                       metadatas=[{"model_key": "t/z", "answer": "c", "sources": "[]", "created_at": "2026-10-23T00:00:00+00:00"}])
removed = cache.invalidate({"t/x"})
left = set(vectordb.get_cache_collection().get()["documents"])
check("4 전체 검색·옛 형식 캐시 삭제, 다른 모델 캐시 유지", removed == 2 and left == {"다른 모델 질문"}, f"삭제 {removed}, 남음 {left}")

# 5. 만료 경계 (시각 고정)
now = datetime(2026, 10, 23, 12, 0, tzinfo=timezone.utc)
day7 = timedelta(days=config.CACHE_MAX_AGE_DAYS)
cases = {
    "정확히 7일 → 만료": cache.is_expired({"created_at": (now - day7).isoformat()}, now) is True,
    "7일-1초 → 유효": cache.is_expired({"created_at": (now - day7 + timedelta(seconds=1)).isoformat()}, now) is False,
    "형식 오류 → 만료": cache.is_expired({"created_at": "어제"}, now) is True,
    "시간대 없음 → 만료": cache.is_expired({"created_at": "2026-10-20T00:00:00"}, now) is True,
    "created_at 없음 → 만료": cache.is_expired({}, now) is True,
}
check("5 만료 경계", all(cases.values()), ", ".join(k for k, v in cases.items() if not v) or "5/5")

# 6. invalidate 실패 → 문서는 안 바뀜, 다음 실행에서 갱신
store("t/inval", SHORT, "s1")
CURRENT["t/inval"], TEXT["t/inval"] = "s2", SHORT
real_invalidate = refresh.cache.invalidate
refresh.cache.invalidate = lambda ids: (_ for _ in ()).throw(RuntimeError("주입된 invalidate 실패"))
r1 = refresh.refresh_models(["t/inval"])
refresh.cache.invalidate = real_invalidate
unchanged_doc = shas_of("t/inval") == {"s1"}
r2 = refresh.refresh_models(["t/inval"])
check("6 invalidate 실패 시 문서 유지 → 다음 실행 갱신", "t/inval" in r1["failed"] and unchanged_doc and r2["updated"] == ["t/inval"])

# 7. 잔여 조각 삭제 실패 → 다음 실행에서 재시도, 옛 조각 0개
store("t/stale", LONG, "s1")
CURRENT["t/stale"], TEXT["t/stale"] = "s2", SHORT
restore = with_failing_collection("delete")
r1 = refresh.refresh_models(["t/stale"])
restore()
retry_needed = not refresh.is_current("t/stale", "s2")
r2 = refresh.refresh_models(["t/stale"])
check("7 잔여 조각 삭제 실패 → 재시도로 정리",
      "t/stale" in r1["failed"] and retry_needed and r2["updated"] == ["t/stale"] and len(chunks_of("t/stale")["ids"]) == 2 and shas_of("t/stale") == {"s2"})

# 8. save_raw 실패 → 다음 실행에서 raw sha 불일치로 재시도
store("t/raw", SHORT, "s1")
CURRENT["t/raw"], TEXT["t/raw"] = "s2", SHORT
real_save = refresh.save_raw
refresh.save_raw = lambda doc: (_ for _ in ()).throw(OSError("주입된 save_raw 실패"))
r1 = refresh.refresh_models(["t/raw"])
refresh.save_raw = real_save
r2 = refresh.refresh_models(["t/raw"])
check("8 save_raw 실패 → 재시도로 raw 갱신", "t/raw" in r1["failed"] and r2["updated"] == ["t/raw"] and refresh.raw_sha("t/raw") == "s2")

# 9. 깨진 raw JSON → 갱신 필요로 보고 복구
store("t/broken", SHORT, "s1")
CURRENT["t/broken"], TEXT["t/broken"] = "s1", SHORT
loaders.raw_path("t/broken").write_text('{"model_id": "t/bro', encoding="utf-8")
r1 = refresh.refresh_models(["t/broken"])
check("9 깨진 raw JSON 복구", r1["updated"] == ["t/broken"] and refresh.raw_sha("t/broken") == "s1")

# 10. os.replace 실패 → 기존 raw 그대로
store("t/replace", SHORT, "s1")
real_replace = loaders.os.replace
loaders.os.replace = lambda a, b: (_ for _ in ()).throw(OSError("주입된 replace 실패"))
try:
    loaders.save_raw(make_doc("t/replace", SHORT, "s2"))
    raised = False
except OSError:
    raised = True
loaders.os.replace = real_replace
check("10 os.replace 실패 시 기존 raw 유지", raised and refresh.raw_sha("t/replace") == "s1")

print(f"\n결과: {sum(results)}/{len(results)} PASS")
