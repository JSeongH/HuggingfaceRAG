import re

from huggingface_hub import HfApi

from huggingfacerag import config
from huggingfacerag.llm import get_chat_model


NO_MODEL = "NONE"
KEYWORD_PROMPT = f"""
너는 질문에서 AI 모델 이름만 뽑아 Hugging Face Hub 검색어로 바꾼다.
- 언어·이미지·음성 등 종류와 상관없이 AI 모델 이름이 있으면 그 이름만 답한다.
- 모델이 여러 개면 한 줄에 하나씩 쓴다.
- 공백은 -로 바꾸고, 버전 번호의 점(.)은 그대로 둔다.
  예: "Llama 3의 라이선스는?" → Llama-3
  예: "Llama 3.1은 몇 개 언어 돼?" → Llama-3.1
  예: "Stable Diffusion은 뭘 만들어?" → stable-diffusion
  예: "gpt-oss-20b와 Qwen2.5-7B 차이는?" → gpt-oss-20b (줄바꿈) Qwen2.5-7B
- 질문에 AI 모델 이름이 없으면 {NO_MODEL} 이라고만 답한다.
설명은 붙이지 않는다.
"""


def extract_model_keywords(question: str) -> list[str]:
    """ 질문에서 Hub 검색어로 쓸 모델 이름들을 뽑는다. 모델 질문이 아니면 빈 리스트 """
    response = get_chat_model().invoke([
        ("system", KEYWORD_PROMPT),
        ("human", question),
    ])
    lines = [line.strip() for line in response.content.splitlines()]
    return [line for line in lines if line and line != NO_MODEL]


def search_hub_models(keyword: str) -> list[str]:
    """ 저장할 후보 model_id 목록. (순서 유지, 중복 제거)
        ① 전체 검색 상위 EXTERNAL_SEARCH_LIMIT개 (조직 무관)
        ② 1등 모델의 조직(공식 조직)에서 이름에 keyword가 들어간 다른 버전들 """
    api = HfApi()
    top_ids = [m.id for m in api.list_models(
        search=keyword,
        sort="downloads",
        limit=config.EXTERNAL_SEARCH_LIMIT,
    )]
    if not top_ids:
        return []

    official_org = top_ids[0].split("/")[0]
    family_ids = [m.id for m in api.list_models(
        author=official_org,
        search=keyword,
        sort="downloads",
        limit=config.EXTERNAL_FAMILY_LIMIT,
    )]
    return list(dict.fromkeys(top_ids + family_ids))


def normalize_name(name: str) -> str:
    """ 소문자로 바꾸고 -, _, 공백을 모두 -로 통일한다. ('.'은 버전 구분이라 남긴다) """
    return re.sub(r"[-_\s]+", "-", name.lower())


def matches_model(model_id: str, keyword: str) -> bool:
    """ 모델 이름(조직 제외)에 keyword가 경계에 맞게 들어 있는지 본다.
        Llama-3 → Meta-Llama-3-8B ✅ / Llama-3.1-8B ❌ (뒤에 .1이 붙으면 다른 버전) """
    name = normalize_name(model_id.split("/")[-1])
    pattern = rf"(^|-){re.escape(normalize_name(keyword))}($|-)"
    return re.search(pattern, name) is not None


def starts_with_model(model_id: str, keyword: str) -> bool:
    """ 모델 이름(조직 제외)이 keyword로 시작하는지 본다. (경계 규칙은 matches_model과 같다)
        gpt-oss-20b → openai/gpt-oss-20b ✅ / cribl-ai/cribl-sft-gpt-oss-20b-lora ❌ """
    name = normalize_name(model_id.split("/")[-1])
    pattern = rf"^{re.escape(normalize_name(keyword))}($|-)"
    return re.search(pattern, name) is not None
