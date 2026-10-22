import time
from openai import OpenAI
from huggingfacerag import config


# LangChain을 거치지 않은 API 순수 응답 시간을 재기 위한 목적으로 OpenAI 직접 호출
client = OpenAI(api_key=config.LLM_API_KEY, base_url=config.LLM_BASE_URL)

prompts = {
    "짧은 질문" : "안녕?",
    "긴 답변 요청" : "Whisper 모델의 특징을 5문단으로 자세히 설명해줘.",
}

for name, prompt in prompts.items():
    for i in range(3):
        start = time.perf_counter()
        client.chat.completions.create(
            model=config.CHAT_MODEL,
            messages=[{"role" : "user",
                       "content" : prompt}],
        )
        elapsed = time.perf_counter() - start
        print(f"{name} #{i+1} : {elapsed:.1f}초")

        start2 = time.perf_counter()
        client.embeddings.create(model=config.EMBEDDING_MODEL, input=prompt)
        elapsed2 = time.perf_counter() - start2
        print(f"Embedding Model {name} #{i+1} : {elapsed2:.1f}초")