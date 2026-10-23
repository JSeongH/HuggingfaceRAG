import re

NOT_IN_DOCS = "제공된 문서에 없습니다"
CITATION = re.compile(r"\[([\d,\s-]+)\]")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
# 주장이 아닌 연결 문장 (예: "주요 차이는 다음과 같습니다.")
LEAD_IN = ("다음과 같습니다", "정리하면")
# 한국어 서술문의 끝: "~다." "~요." (뒤에 인용 번호가 붙을 수 있음)
CLAIM_END = re.compile(r"[다요][.!?]?(\s*\[[\d,\s-]+\])*[.!?]?$")


def split_sentences(text: str) -> list[str]:
    """ 줄 단위로 나눈 뒤, 한 줄 안에서는 "~다." "~요." 뒤에서 나눈다.
        "1. 파라미터 수"처럼 목록 번호의 점에서는 나누지 않는다. """
    sentences = []
    for line in text.splitlines():
        line = line.strip(" -•*#\t")
        if line:
            sentences += [s.strip() for s in re.split(r"(?<=[다요][.!?])\s+", line) if s.strip()]
    return sentences


def is_claim(sentence: str) -> bool:
    """ 근거가 필요한 서술문인가. 소제목("1. 파라미터 수")·연결 문장은 검사하지 않는다. """
    if any(phrase in sentence for phrase in LEAD_IN):
        return False
    return CLAIM_END.search(sentence) is not None


def cited_numbers(sentence: str) -> set[int]:
    """ 문장에 붙은 인용 번호들. [1], [1, 2], [1-3] 모두 받는다. """
    nums = set()
    for inside in CITATION.findall(sentence):
        nums.update(int(n) for n in re.findall(r"\d+", inside))
    return nums


def numbers_in(text: str) -> set[str]:
    """ 비교용 숫자: 쉼표는 지운다 (131,072 → 131072). 인용 번호는 미리 빼고 부른다. """
    return {n.replace(",", "") for n in NUMBER.findall(text)}


def remove_sentences(answer: str, issues: list[dict]) -> str:
    """ 문제가 있는 문장을 답변에서 빼고, 그래서 비게 된 줄(목록 기호만 남은 줄)도 지운다. """
    text = answer
    for issue in issues:
        text = text.replace(issue["sentence"], "")
    lines = [line.rstrip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line.strip(" -•*#\t") or not line.strip())


def verify(answer: str, hits: list[dict]) -> list[dict]:
    """ 문장마다 문제를 찾아 돌려준다. 빈 리스트면 규칙 검사 통과. """
    issues = []
    for sentence in split_sentences(answer):
        if NOT_IN_DOCS in sentence or not is_claim(sentence):
            continue
        nos = cited_numbers(sentence)
        if not nos:
            issues.append({"sentence": sentence, "problem": "인용 번호 없음"})
            continue
        bad = sorted(n for n in nos if not 1 <= n <= len(hits))
        if bad:
            issues.append({"sentence": sentence, "problem": f"없는 번호 {bad}"})
            continue
        evidence = " ".join(hits[n - 1]["text"] for n in nos)
        missing = numbers_in(CITATION.sub("", sentence)) - numbers_in(evidence)
        if missing:
            issues.append({"sentence": sentence, "problem": f"출처에 없는 숫자 {sorted(missing)}"})
    return issues
