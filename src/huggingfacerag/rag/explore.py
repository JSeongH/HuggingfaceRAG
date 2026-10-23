"""
조건 기반 모델 탐색 (8-6).

자연어 조건 → (LLM) 메타데이터 조건으로 해석 → (LLM) 해석이 원문과 같은 뜻인지 확인
→ (코드) 항목 메타데이터 컬렉션에서 조건에 맞는 모델 판정 → (LLM) 후보 중 선별(번호만) → 최종 = 선별 ∩ 코드 판정.
조건 충족은 코드가 메타데이터로 판정하고, 카드의 이유도 코드가 확인한 값으로 만든다 (LLM이 쓴 문장은 화면에 나가지 않음).
메타데이터 필드로 확인할 수 없는 조건("가벼운", "성능 좋은")은 결과를 내지 않고 안내한다.
"""
import json
import re

from huggingfacerag import config
from huggingfacerag.llm import get_chat_model, get_embeddings
from huggingfacerag.schema import METADATA_FILTER_FIELDS
from huggingfacerag.store.vectordb import get_collection, get_metadata_collection

# 화면·해석 확인 문장에 쓰는 필드 이름
FIELD_LABELS = {
    "license": "라이선스",
    "pipeline_tag": "작업 종류",
    "library_name": "라이브러리",
    "languages": "지원 언어",
    "base_model": "기반 모델",
}
OPS = ("any", "all", "none")
METADATA_KIND = "모델 메타데이터"   # 출처 유형 (generator.SOURCE_KIND["summary"]와 같은 문구)

FILTER_PROMPT = """
[role]
너는 사용자가 원하는 Hugging Face 모델의 조건을 메타데이터 조건으로 바꾸는 도우미야.

[fields]
{fields}

[rules]
1. JSON 객체 하나만 출력해. 설명·코드 블록 표시는 쓰지 마.
   {{"conditions": [{{"field": "...", "op": "any|all|none", "values": ["..."]}}], "unsupported": ["..."]}}
2. field는 위 [fields]의 이름만 써. op: any = 값 중 하나라도 가짐, all = 값을 모두 가짐, none = 값을 하나도 안 가짐.
3. values는 가능하면 [fields]에 보이는 실제 값으로 바꿔 써 (예: 음성 인식 → automatic-speech-recognition, 한국어 → ko).
   목록에 없는 값이어도 사용자가 말한 조건이면 버리지 말고 그대로 써.
4. 위 필드로 나타낼 수 없는 조건(크기, 속도, 성능, 메모리 등)은 사용자가 쓴 표현 그대로 unsupported에 넣어. 절대 빼지 마.
"""

CHECK_PROMPT = """
[role]
너는 조건 해석을 검사하는 도우미야.

[rules]
1. [원문]의 조건과 [해석]의 문장들이 같은 뜻인지 확인해.
2. JSON 객체 하나만 출력해: {"same": true|false, "missing": ["원문에 있는데 해석에 없는 조건"], "wrong": ["원문과 뜻이 다른 해석 문장"]}
3. 해석의 값은 Hugging Face 메타데이터 표기야. 표기가 달라도 같은 것을 가리키면 같은 뜻이야.
   (예: automatic-speech-recognition = 음성 인식, text-generation = 텍스트 생성, token-classification = 토큰 분류,
   image-text-to-text = 이미지와 텍스트를 받아 텍스트를 만듦, llama3.2 = Llama 3.2 라이선스, ko = 한국어, en = 영어)
4. "모델", "찾아줘", "~인", "~의" 같은 말은 조건이 아니야. missing에는 해석에 없는 실제 조건(속성)만 넣어.
5. 조건이 하나라도 빠지거나 뜻이 바뀌면(예: "아닌"이 사라짐, "모두"가 "하나라도"로 바뀜) same은 false야.
"""

SELECT_PROMPT = """
[role]
너는 Hugging Face 모델 큐레이터야.

[rules]
1. [후보]는 번호가 붙은 모델 메타데이터야. [조건]을 모두 만족하는 후보의 번호만 골라.
2. 반드시 [후보]에 적힌 내용으로만 판단하고, 확실하지 않으면 빼.
3. JSON 객체 하나만 출력해: {"selected": [번호, ...]}
"""


def split_values(value: str) -> set[str]:
    return set(filter(None, value.split("|")))


def load_models() -> tuple[list[dict], int]:
    """ 탐색에 쓸 모델들과, 갱신이 덜 끝나(두 컬렉션 sha가 다르거나 한쪽이 없음) 뺀 모델 수 """
    summary_sha = {m["model_id"]: m.get("sha")
                   for m in get_collection().get(where={"chunk_type": "summary"}, include=["metadatas"])["metadatas"]}
    got = get_metadata_collection().get(include=["metadatas", "documents"])
    models = []
    for model_id, meta, text in zip(got["ids"], got["metadatas"], got["documents"]):
        if model_id in summary_sha and summary_sha[model_id] == meta.get("sha"):
            models.append({"model_id": model_id, "text": text, "metadata": meta,
                           "values": {field: split_values(meta.get(field, "")) for field in METADATA_FILTER_FIELDS}})
    stale = len(set(summary_sha) | set(got["ids"])) - len(models)
    return models, stale


def vocabulary(models: list[dict]) -> dict[str, list[str]]:
    """ 필드별 실제 값 목록 (해석 프롬프트에 보여 준다) """
    return {field: sorted(set().union(*(m["values"][field] for m in models))) for field in METADATA_FILTER_FIELDS}


def parse_json(text: str):
    """ LLM 출력의 JSON. 코드 블록 표시(```json)는 벗긴다. 실패하면 ValueError """
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    return json.loads(text)


def normalize_conditions(raw: dict) -> tuple[list[dict], list[str]]:
    """ 해석 결과 검사. 지원 필드·op가 아니거나 값이 비면 그 조건은 unsupported로 옮긴다 (버리지 않음) """
    if not isinstance(raw, dict):
        raise ValueError("해석 결과가 JSON 객체가 아님")
    conditions, unsupported = [], [str(u) for u in raw.get("unsupported") or [] if str(u).strip()]
    for cond in raw.get("conditions") or []:
        field = cond.get("field") if isinstance(cond, dict) else None
        op = cond.get("op") if isinstance(cond, dict) else None
        values = cond.get("values") if isinstance(cond, dict) else None
        if field not in METADATA_FILTER_FIELDS or op not in OPS or not isinstance(values, list):
            unsupported.append(json.dumps(cond, ensure_ascii=False))
            continue
        values = sorted({str(v).strip().lower() for v in values if str(v).strip()})
        if not values:
            unsupported.append(json.dumps(cond, ensure_ascii=False))
            continue
        conditions.append({"field": field, "op": op, "values": values})
    return conditions, unsupported


def describe(cond: dict) -> str:
    """ 해석 확인·화면 표시용 한국어 문장 (코드가 만든다) """
    label, values = FIELD_LABELS[cond["field"]], ", ".join(cond["values"])
    subject = label + ("이" if label.endswith("모델") else "가")   # 받침 있는 이름(기반 모델)만 "이"
    if cond["op"] == "any":
        return f"{subject} {values}이다" if len(cond["values"]) == 1 else f"{subject} {values} 중 하나다"
    if cond["op"] == "all":
        return f"{label}에 {values}가 모두 있다"
    return f"{subject} {values}가 아니다" if len(cond["values"]) == 1 else f"{subject} {values} 중 어느 것도 아니다"


def matches(model: dict, cond: dict) -> bool:
    """ 코드 판정. 그 필드 값을 모르면(누락) any·all·none 모두 불통과 — "아니다"도 확인할 수 없다 """
    have, want = model["values"][cond["field"]], set(cond["values"])
    if not have:
        return False
    if cond["op"] == "any":
        return bool(have & want)
    if cond["op"] == "all":
        return want <= have
    return not (have & want)


def card_reason(model: dict, conditions: list[dict]) -> str:
    """ 카드의 이유: 조건에 쓰인 필드마다 그 모델의 실제 값. 지원 언어처럼 값이 많으면 조건에 쓴 값만 보여 준다 """
    parts = []
    for field in dict.fromkeys(c["field"] for c in conditions):
        have = sorted(model["values"][field])
        asked = set().union(*(set(c["values"]) for c in conditions if c["field"] == field))
        shown = [v for v in have if v in asked] or have
        extra = f" 외 {len(have) - len(shown)}개" if len(have) > len(shown) else ""
        parts.append(f"{FIELD_LABELS[field]}: {', '.join(shown)}{extra}")
    return " · ".join(parts)


def rank(condition: str, models: list[dict]) -> list[dict]:
    """ 선별 프롬프트에 넣을 순서: 조건과 가까운 순 (판정에는 쓰지 않는다) """
    result = get_metadata_collection().query(
        query_embeddings=[get_embeddings().embed_query(condition)],
        n_results=len(models),
        where={"model_id": {"$in": [m["model_id"] for m in models]}},
        include=[],
    )
    order = {model_id: i for i, model_id in enumerate(result["ids"][0])}
    return sorted(models, key=lambda m: order.get(m["model_id"], len(order)))


def ask_json(system_prompt: str, human: str):
    return parse_json(get_chat_model().invoke([("system", system_prompt), ("human", human)]).content)


def interpret(condition: str, models: list[dict]) -> tuple[list[dict], list[str]]:
    """ 자연어 조건 → (조건 목록, 확인할 수 없는 부분). 해석 확인에서 어긋나면 그 내용을 unsupported에 넣는다 """
    vocab = vocabulary(models)
    fields = "\n".join(f"- {field} ({FIELD_LABELS[field]}): {', '.join(values)}" for field, values in vocab.items())
    conditions, unsupported = normalize_conditions(ask_json(FILTER_PROMPT.format(fields=fields), condition))
    if unsupported:
        return conditions, unsupported
    if not conditions:
        return [], [condition]   # 아무 조건도 메타데이터로 해석하지 못함
    sentences = "\n".join(f"- {describe(c)}" for c in conditions)
    check = ask_json(CHECK_PROMPT, f"[원문]\n{condition}\n\n[해석]\n{sentences}")
    if not isinstance(check, dict):
        raise ValueError("해석 확인 결과가 JSON 객체가 아님")
    problems = [str(p) for p in (check.get("missing") or []) + (check.get("wrong") or [])]
    if check.get("same") is not True or problems:
        return conditions, problems or ["해석이 원문과 같은 뜻인지 확인하지 못함"]
    return conditions, []


def select(condition: str, candidates: list[dict]) -> list[int]:
    """ LLM 선별: 후보 번호(1부터)만 받는다. 범위 밖·중복·정수 아님은 버린다 """
    listing = "\n\n".join(f"[{i}] ({METADATA_KIND}) {m['model_id']}\n{m['text']}" for i, m in enumerate(candidates, start=1))
    raw = ask_json(SELECT_PROMPT, f"[후보]\n{listing}\n\n[조건]\n{condition}")
    picked = raw.get("selected") if isinstance(raw, dict) else None
    if not isinstance(picked, list):
        raise ValueError("선별 결과에 selected 목록이 없음")
    return list(dict.fromkeys(n for n in picked if isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= len(candidates)))


def find_models(condition: str) -> dict:
    """ 반환 status: ok / none / unverified / unsupported / too_many / failed (README·화면 문구 참고) """
    result = {"condition": condition, "status": "failed", "conditions": [], "described": [], "unsupported": [],
              "matched": 0, "unknown": 0, "stale": 0, "not_selected": 0, "models": []}
    models, result["stale"] = load_models()
    try:
        conditions, unsupported = interpret(condition, models)
    except (ValueError, AttributeError, TypeError):
        return result   # JSON이 아니거나 모양이 다름 → 지어내지 않고 실패
    result.update(conditions=conditions, described=[describe(c) for c in conditions], unsupported=unsupported)
    if unsupported:
        result["status"] = "unsupported"
        return result

    fields = {c["field"] for c in conditions}
    passed = [m for m in models if all(matches(m, c) for c in conditions)]
    # 조건에 쓴 필드 값이 없어 확인하지 못한 모델 (none일 때 "없다"고 단정하지 않으려고 센다)
    result["unknown"] = sum(1 for m in models if m not in passed and any(not m["values"][f] for f in fields))
    result["matched"] = len(passed)
    if not passed:
        result["status"] = "none"
        return result
    if len(passed) > config.EXPLORE_CANDIDATES:
        result["status"] = "too_many"
        return result

    candidates = rank(condition, passed)
    try:
        picked = select(condition, candidates)
    except (ValueError, AttributeError, TypeError):
        result["status"] = "unverified"
        return result
    for n in picked:
        model = candidates[n - 1]
        meta = model["metadata"]
        result["models"].append({"model_id": model["model_id"], "title": meta["title"], "url": meta["source_url"],
                                 "reason": f"{card_reason(model, conditions)} [1]", "kinds": [METADATA_KIND]})
    result["not_selected"] = len(passed) - len(result["models"])   # 코드 판정은 통과했지만 LLM이 고르지 않은 수
    result["status"] = "ok" if result["models"] else "unverified"
    return result
