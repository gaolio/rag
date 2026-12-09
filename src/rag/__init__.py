from rag.chunk.markdown import load_markdown_files, split_markdown_content
from rag.store.vector_store import hybrid_search_with_rerank, save_to_vector_store


def get_chunks():
    """加载知识库目录下全部 Markdown 并切分为 chunks。"""
    files = load_markdown_files()
    if not files:
        print("未找到 markdown 文件")
        return

    # print(files, len(files))
    chunks_result = []
    for path, text in files:
        chunks = split_markdown_content(text)
        chunks_result.append(chunks)
        # print("=" * 80)
        # print(f"文件: {path}")
        # print(f"拆分块数: {len(chunks)}")
        # print("=" * 80)
        # for index, chunk in enumerate(chunks, start=1):
        #     print(f"\n----- chunk {index} | {len(chunk.page_content)} chars -----")
        #     print(f"metadata: {chunk.metadata}")
        #     print(chunk.page_content)
    return chunks_result


def query():
    """对示例问题执行混合检索并打印结果。"""
    result = hybrid_search_with_rerank(query="前端错误类型有哪些")
    print(result)


def main() -> None:
    """本地调试入口：切分入库后执行一次示例查询。"""
    chunks = get_chunks()
    if chunks and len(chunks):
        # print(chunks, "嘿嘿嘿😁")
        for chunk in chunks:
            save_to_vector_store(chunk)

    query()
