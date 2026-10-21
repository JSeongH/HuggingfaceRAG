from huggingface_hub import HfApi


api = HfApi()
for model_id in ["BAAI/bge-m3", "Qwen/Qwen2.5-7B-Instruct", "openai/whisper-large-v3"]:
    m = api.model_info(model_id, expand=[
        "author", "baseModels", "downloads", "library_name",
        "likes", "model-index", "pipeline_tag", "tags",
        "cardData", "lastModified",
    ])
    print("==="*20)
    print("Index : ", m.model_index)
    print("Model : ", model_id)
    print("Author : ", m.author)
    print("BaseModel : ", m.base_models)
    print("CardData : ", m.cardData)
    print("Downloads : ", m.downloads)
    print("Libraries : ", m.library_name)
    print("Likes : ", m.likes)
    print("Pipline_tag : ", m.pipeline_tag)
    print("Tags : ", m.tags)
    print("LastModified : ", m.lastModified)