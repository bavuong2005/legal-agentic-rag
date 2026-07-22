from backend.retriever_custom import retrieve
from backend.generator import generate_answer

def ask_law(question, k=5):
    """
    Ask a legal question and get answer with sources
    
    Args:
        question: User question
        k: Number of chunks to retrieve (default: 5)
    
    Returns:
        (answer_text, sources_list)
    """
    import time
    
    # Step 1: Retrieve context
    print("🔍 Retrieving context...")
    t0 = time.time()
    context, sources = retrieve(question, k=k)
    print(f"⏱️  Retrieval time: {time.time() - t0:.2f}s")
    
    # Step 2: Generate answer
    print("🤖 Generating answer...")
    answer, sources = generate_answer(question, context, sources)
    
    return answer, sources

if __name__ == "__main__":
    from backend.tools import RetrieveLawInput, retrieve_law_tool, CalculateFineInput, calculate_fine_tool
    
    print("\n" + "="*60)
    print("🧪 KIỂM TRA TOOLS ĐỘC LẬP (PHASE 1)")
    print("="*60)
    
    # 1. Test Retrieve Tool
    print("\n[TEST 1] Gọi RetrieveLaw Tool...")
    ret_input = RetrieveLawInput(query="ô tô chạy sang làn xe máy")
    ret_result = retrieve_law_tool(ret_input)
    print(f"Độ dài kết quả trả về: {len(ret_result)} ký tự.")
    print("Một phần kết quả:\n", ret_result[:300] + "...\n")
    
    # 2. Test Calculate Fine Tool
    print("\n[TEST 2] Gọi CalculateFine Tool...")
    calc_input = CalculateFineInput(vehicle_type="ô tô", violation="vượt đèn đỏ")
    calc_result = calculate_fine_tool(calc_input)
    print("Kết quả:", calc_result)
    
    # 3. Test luồng RAG cũ để đảm bảo không bị hỏng
    print("\n[TEST 3] Kiểm tra luồng RAG cũ...")
    q = "Đi xe máy không đội mũ bảo hiểm bị phạt bao nhiêu?"
    ans, src = ask_law(q, k=2) # k nhỏ cho nhanh
    print("Câu hỏi:", q)
    print("Trả lời cũ:", ans[:100] + "...")
    print("="*60)
