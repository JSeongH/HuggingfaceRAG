from langchain_openai import ChatOpenAI
from langchain_openai import OpenAIEmbeddings
from huggingfacerag import config
from functools import lru_cache
# import logging
# logging.basicConfig(level=DEBUG)



@lru_cache
def get_chat_model():
    return ChatOpenAI(model=config.CHAT_MODEL, api_key=config.LLM_API_KEY, base_url=config.LLM_BASE_URL, timeout=config.CHAT_TIMEOUT, temperature=0)


@lru_cache
def get_embeddings():
    return OpenAIEmbeddings(model=config.EMBEDDING_MODEL, api_key=config.LLM_API_KEY, base_url=config.LLM_BASE_URL)