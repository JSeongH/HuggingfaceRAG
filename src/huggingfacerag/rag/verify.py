import re

NOT_IN_DOCS = "제공된 문서에 없습니다"
CITATION = re.compile(r"\[([\d,\s-]+)\]")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
# 주장이 아닌 연결 문장 (예: "주요 차이는 다음과 같습니다.")
LEAD_IN = ("다음과 같습니다", "정리하면")
# 한국어 서술문의 끝: "~다." "~요." (뒤에 인용 번호가 붙을 수 있음)
CLAIM_END = re.compile(r"[다요][.!?]?(\s*\[[\d,\s-]+\])*[.!?]?$")


# 한 문장: "~다." "~요."까지 + 그 뒤에 붙은 인용 번호. "~다. [1]"·"~다 [1]."·"~다.  [1][2]" 모두 번호를 그 문장에 붙이고,
# 다음 문장은 따로 자른다 (번호가 떨어져 나가거나, 다음 문장이 앞 문장의 번호를 빌려 쓰지 않게)
_CITE = r"(?:\s*\[[\d,\s-]+\])*"
SENTENCE = re.compile(rf"\S.*?[다요]{_CITE}[.!?]{_CITE}(?=\s|$)|\S.*")


def split_sentences(text: str) -> list[str]:
    """ 줄 단위로 나눈 뒤, 한 줄 안에서는 "~다." "~요."(+ 인용 번호) 뒤에서 나눈다.
        "1. 파라미터 수"처럼 목록 번호의 점에서는 나누지 않는다.
        verify_table이 검사하는 표 블록의 줄만 건너뛴다 (블록 밖의 표 모양 줄은 문장으로 남겨 verify가 잡는다) """
    lines = text.splitlines()
    table_lines = {k for start, end in table_blocks(lines) for k in range(start, end)}
    sentences = []
    for k, line in enumerate(lines):
        if k in table_lines:
            continue
        if is_table_line(line):
            sentences.append(line.strip())   # 블록 밖 표 줄은 칸 속 "~다."에서 자르지 않고 줄째로 (verify가 뺀다)
            continue
        line = line.strip(" -•*#\t")
        if line:
            sentences += [s.strip() for s in SENTENCE.findall(line) if s.strip()]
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
    """ 문제가 있는 문장을 답변에서 빼고, 그래서 비게 된 줄(목록 기호나 인용 번호만 남은 줄)도 지운다.
        인용 번호만 남은 줄을 지우지 않으면 빠진 문장의 번호가 출처로 계산된다 """
    text = answer
    for issue in issues:
        text = text.replace(issue["sentence"], "")
    lines = [line.rstrip() for line in text.splitlines()]
    return "\n".join(line for line in lines if CITATION.sub("", line).strip(" -•*#.\t") or not line.strip())


def verify(answer: str, hits: list[dict]) -> list[dict]:
    """ 문장마다 문제를 찾아 돌려준다. 빈 리스트면 규칙 검사 통과. """
    issues = []
    for sentence in split_sentences(answer):
        if is_table_line(sentence):
            # 구분선 없는 표 줄은 칸을 검사할 수 없고 "~다."로 끝나지 않아 주장 검사도 건너뛰게 된다 → 뺀다
            issues.append({"sentence": sentence, "problem": "검사할 수 없는 표 줄"})
            continue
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


# ---------- 표 검사 (비교표, 질의응답 답변의 표도 같은 규칙) ----------
TABLE_NOT_IN_DOCS = "문서에 없음"
UNVERIFIED_CELL = "확인되지 않음"
SEPARATOR = re.compile(r"^\|\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?$")


def is_table_line(line: str) -> bool:
    stripped = line.strip()
    return stripped.startswith("|") and stripped.endswith("|") and len(stripped) > 1


def table_cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def clean_header(cell: str) -> str:
    """ 머리 칸 비교용: 백틱·굵게 표시와 앞뒤 공백 제거 """
    return cell.replace("`", "").replace("**", "").strip()


def table_blocks(lines: list[str]) -> list[tuple[int, int]]:
    """ 표 블록의 (시작 줄, 끝 줄+1). 둘째 줄이 구분선인 연속한 표 줄만 표로 본다 """
    blocks, i = [], 0
    while i < len(lines):
        if is_table_line(lines[i]) and i + 1 < len(lines) and SEPARATOR.match(lines[i + 1].strip()):
            j = i + 2
            while j < len(lines) and is_table_line(lines[j]):
                j += 1
            blocks.append((i, j))
            i = j
        else:
            i += 1
    return blocks


def check_cell(cell: str, hits: list[dict], column_model: str | None) -> str | None:
    """ 값 칸 하나의 문제. 없으면 None """
    if cell == TABLE_NOT_IN_DOCS:
        return None
    nos = cited_numbers(cell)
    if not nos:
        return "인용 번호 없음"
    bad = sorted(n for n in nos if not 1 <= n <= len(hits))
    if bad:
        return f"없는 번호 {bad}"
    if column_model and any(hits[n - 1]["metadata"].get("model_id") != column_model for n in nos):
        return "다른 모델의 근거"
    evidence = " ".join(hits[n - 1]["text"] for n in nos)
    missing = numbers_in(CITATION.sub("", cell)) - numbers_in(evidence)
    if missing:
        return f"출처에 없는 숫자 {sorted(missing)}"
    return None


def verify_table(answer: str, hits: list[dict], column_models: list[str] | None = None):
    """ 답변 속 표를 칸 단위로 검사한다. 문제 칸은 '확인되지 않음'으로 바꾼다.
        column_models(비교표)가 있으면 표가 정확히 1개, 머리행이 ["항목", A, B]와 같아야 하고
        아니면 None(어느 열이 어느 모델인지 확신할 수 없으면 보여 주지 않는다).
        반환: (고친 답변, 문제 목록) 또는 None """
    lines = answer.splitlines()
    blocks = table_blocks(lines)
    issues = []
    if column_models is not None:
        if len(blocks) != 1:
            return None
        header = [clean_header(c) for c in table_cells(lines[blocks[0][0]])]
        if header != ["항목", *column_models]:
            return None
    drop = set()
    for start, end in blocks:
        width = len(table_cells(lines[start]))
        for k in range(start + 2, end):
            cells = table_cells(lines[k])
            if column_models is not None and len(cells) != width:
                issues.append({"sentence": lines[k], "problem": "칸 수가 머리행과 다름"})
                drop.add(k)
                continue
            for c in range(1, len(cells)):
                model = column_models[c - 1] if column_models is not None and c - 1 < len(column_models) else None
                problem = check_cell(cells[c], hits, model)
                if problem:
                    issues.append({"sentence": f"{cells[0]} | {cells[c]}", "problem": problem})
                    cells[c] = UNVERIFIED_CELL
            lines[k] = "| " + " | ".join(cells) + " |"
    return "\n".join(l for i, l in enumerate(lines) if i not in drop), issues
