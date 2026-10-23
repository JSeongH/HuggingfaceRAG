"""
RAG 파이프라인(LangGraph) 구조 출력 (retrieve와 generate 두 노드로 구성되어 있는지 확인).
  uv run python scripts/show_graph.py
"""
from huggingfacerag.rag.generator import get_rag_graph

graph = get_rag_graph().get_graph()
print("노드:", [n for n in graph.nodes if not n.startswith("__")])
print()
print(graph.draw_mermaid())
