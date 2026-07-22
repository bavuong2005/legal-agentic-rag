# -*- coding: utf-8 -*-
"""
Agent Tools for Legal QA System
"""
from typing import Optional
from pydantic import BaseModel, Field
from langchain_core.tools import tool
from backend.retriever_custom import retrieve

# ==========================================
# TOOL 1: Retrieve Law Tool
# ==========================================
class RetrieveLawInput(BaseModel):
    query: str = Field(description="Từ khóa hoặc câu hỏi cần tra cứu luật giao thông.")

@tool(args_schema=RetrieveLawInput)
def retrieve_law_tool(query: str, **kwargs) -> str:
    """
    Sử dụng tool này khi cần tra cứu các điều luật, nghị định giao thông đường bộ.
    Trả về nội dung điều luật liên quan.
    """
    print(f"🔧 [Tool Execution] retrieve_law_tool: query='{query}'")
    context, sources = retrieve(query, k=5)
    
    if not context.strip():
        return "Không tìm thấy điều luật nào liên quan đến truy vấn này."
        
    return f"Nội dung luật tìm được:\n{context}\n\nNguồn tham khảo: {sources}"



# ==========================================
# TOOL 3: Clarification Tool
# ==========================================
class ClarificationInput(BaseModel):
    missing_info: str = Field(description="Thông tin bị thiếu cần hỏi thêm người dùng (ví dụ: 'loại phương tiện').")
    question_to_ask: str = Field(description="Câu hỏi chi tiết để hỏi người dùng.")

@tool(args_schema=ClarificationInput)
def clarification_tool(missing_info: str, question_to_ask: str, **kwargs) -> str:
    """
    Sử dụng tool này khi câu hỏi của người dùng thiếu thông tin quan trọng (ví dụ hỏi phạt bao nhiêu nhưng chưa nói rõ đi xe gì).
    """
    print(f"🔧 [Tool Execution] clarification_tool: asking='{question_to_ask}'")
    return f"SYSTEM_REQUEST_CLARIFICATION: {question_to_ask}"
