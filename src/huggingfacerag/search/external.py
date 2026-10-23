from huggingface_hub import HfApi

from huggingfacerag import config
from huggingfacerag.llm import get_chat_model


NO_MODEL = "NONE"
KEYWORD_PROMPT = f"""
너는 질문에서 AI 모델 이름만 뽑아 Hugging Face Hub 검색어로 바꾼다.
- 언어·이미지·음성 등 종류와 상관없이 AI 모델 이름이 있으면 그 이름만 한 줄로 답한다.
  예: "Llama 3의 라이선스는?" → Llama-3
  예: "Stable Diffusion은 뭘 만들어?" → stable-diffusion
- 질문에 AI 모델 이름이 없으면 {NO_MODEL} 이라고만 답한다.
설명은 붙이지 않는다.
"""


def extract_model_keyword(question: str) -> str | None:
    """ 질문에서 Hub 검색어로 쓸 모델 이름을 뽑는다. 모델 질문이 아니면 None """
    response = get_chat_model().invoke([
        ("system", KEYWORD_PROMPT),
        ("human", question),
    ])
    keyword = response.content.strip()
    return None if keyword == NO_MODEL else keyword


def search_hub_models(keyword: str) -> list[str]:
    """ 이름에 keyword가 들어간 모델을 다운로드 순으로 찾아 model_id 목록을 돌려준다. """
    models = HfApi().list_models(
        search=keyword,
        sort="downloads",
        limit=config.EXTERNAL_SEARCH_LIMIT,
    )
    return [m.id for m in models]