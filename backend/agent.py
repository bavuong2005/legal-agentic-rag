# -*- coding: utf-8 -*-
"""
Advanced LangGraph Agent for Legal QA System (Phase 3)
"""
import os
from typing import Annotated, TypedDict, Literal
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, ToolMessage, SystemMessage
from pydantic import BaseModel, Field
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from langchain_google_genai import ChatGoogleGenerativeAI
from dotenv import load_dotenv

from backend.tools import retrieve_law_tool, clarification_tool

load_dotenv()

# ==========================================
# 1. Định nghĩa Agent State (Bộ nhớ)
# ==========================================
class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    retry_count: int  # Số lần đã tự động rewrite & tìm lại

# ==========================================
# 2. Khởi tạo LLM và Tools
# ==========================================
tools = [retrieve_law_tool, clarification_tool]

# Sử dụng gemini-2.5-flash
llm = ChatGoogleGenerativeAI(model="gemini-2.5-flash", temperature=0.1)

# Gắn tools vào LLM
llm_with_tools = llm.bind_tools(tools)

# LLM dùng cho việc chấm điểm (Grade)
# Yêu cầu LLM trả về cấu trúc JSON nghiêm ngặt
class GradeResult(BaseModel):
    is_relevant: str = Field(description="'yes' nếu tài liệu chứa thông tin trả lời được câu hỏi, 'no' nếu không")

grader_llm = llm.with_structured_output(GradeResult)

# ==========================================
# 3. Xây dựng các Nodes
# ==========================================
def chatbot_node(state: AgentState):
    """Node gọi mô hình ngôn ngữ (Đóng vai trò Planner/Router/Generator)."""
    messages = state['messages']
    
    # Prompt định hướng cho LLM
    system_prompt = """
    Bạn là trợ lý pháp lý AI xuất sắc nhất Việt Nam về Luật Giao Thông Đường Bộ.
    Nhiệm vụ của bạn là sử dụng CÔNG CỤ một cách thông minh để trả lời câu hỏi của người dùng.
    Quy tắc:
    1. Để tra cứu mức phạt hoặc quy định, BẮT BUỘC gọi `retrieve_law_tool`. 
    2. Nếu người dùng hỏi mức phạt nhưng thiếu "Loại phương tiện" (xe máy, ô tô, xe đạp, người đi bộ...), BẮT BUỘC gọi tool `clarification_tool` để hỏi lại họ. TUYỆT ĐỐI KHÔNG tự liệt kê danh sách tất cả phương tiện khi người dùng chưa nêu rõ loại xe.
    3. Trả lời trực tiếp, rõ ràng. Sau khi có kết quả từ tool, luôn đưa ra câu trả lời cuối cùng thân thiện, dễ hiểu, trình bày mạch lạc bằng các gạch đầu dòng.
    4. Cấm bịa đặt thông tin. Nếu hệ thống thông báo không tìm thấy luật sau nhiều lần thử, hãy xin lỗi người dùng.
    """
    
    # Chèn system prompt vào đầu
    if not isinstance(messages[0], tuple) or messages[0][0] != "system":
        messages = [("system", system_prompt)] + messages
        
    response = llm_with_tools.invoke(messages)
    return {"messages": [response]}

def grade_documents_node(state: AgentState):
    """Node Reflection: Đọc kết quả từ retrieve_law_tool và chấm điểm xem có liên quan không."""
    messages = state["messages"]
    last_message = messages[-1]
    
    # Lấy câu hỏi gốc của user (câu HumanMessage gần nhất)
    question = ""
    for m in reversed(messages):
        if isinstance(m, HumanMessage):
            question = m.content
            break
            
    docs = last_message.content
    
    print("🧠 [Reflection] Đang chấm điểm tài liệu lấy từ Weaviate...")
    
    prompt = f"""
    Bạn là một giám khảo. Hãy xem xét liệu tài liệu sau đây có chứa thông tin để trả lời câu hỏi của người dùng không.
    Câu hỏi: {question}
    Tài liệu: {docs}
    
    Chỉ cần trả về 'yes' hoặc 'no'. 'yes' nghĩa là tài liệu có chứa từ khóa hoặc quy định liên quan.
    """
    
    result = grader_llm.invoke(prompt)
    is_relevant = result.is_relevant.lower() == 'yes'
    
    if is_relevant:
        print("✅ [Reflection] Tài liệu HỢP LỆ, chuyển sang bước trả lời.")
        return {"messages": [AIMessage(content="[SYSTEM LOG] The retrieved documents are relevant. Generate the final answer.")]}
    else:
        print("❌ [Reflection] Tài liệu LẠC ĐỀ, cần tìm kiếm lại.")
        return {"messages": [AIMessage(content="[SYSTEM LOG] The retrieved documents are IRRELEVANT.")]}

def rewrite_query_node(state: AgentState):
    """Node Rewrite: Viết lại câu hỏi tốt hơn để tìm kiếm lại."""
    print("✍️ [Rewrite] Đang viết lại câu truy vấn...")
    messages = state["messages"]
    question = ""
    for m in reversed(messages):
        if isinstance(m, HumanMessage):
            question = m.content
            break
            
    prompt = f"""
    Câu hỏi ban đầu của người dùng là: "{question}".
    Câu hỏi này khi tìm kiếm trong cơ sở dữ liệu luật pháp không ra kết quả (có thể do dùng từ lóng, viết tắt, hoặc thiếu từ khóa luật).
    Hãy viết lại câu hỏi này thành một câu ngắn gọn, chứa các thuật ngữ pháp lý chuẩn xác để tra cứu lại.
    Ví dụ: "trẻ trâu nẹt pô phạt nhiêu" -> "xử phạt hành vi điều khiển xe mô tô nổ máy rú ga liên tục"
    Chỉ in ra câu hỏi mới, không giải thích gì thêm.
    """
    
    new_query = llm.invoke(prompt).content.strip()
    print(f"🔄 [Rewrite] Câu truy vấn mới: '{new_query}'")
    
    # Tăng biến đếm
    retry = state.get("retry_count", 0) + 1
    
    # Bơm câu lệnh cho LLM để nó tự gọi tool với query mới
    system_msg = HumanMessage(content=f"Tài liệu trước đó không khớp. Hãy tra cứu lại (gọi retrieve_law_tool) với từ khóa chuẩn xác sau: {new_query}")
    
    return {"messages": [system_msg], "retry_count": retry}

# ==========================================
# 4. Các điều kiện rẽ nhánh (Edges)
# ==========================================
def after_tool_condition(state: AgentState) -> Literal["grade_documents", "chatbot"]:
    """Sau khi Tool chạy xong, quyết định đi đâu."""
    last_message = state["messages"][-1]
    
    # Nếu tool vừa chạy là retrieve_law_tool, phải qua bước Grade
    if isinstance(last_message, ToolMessage) and last_message.name == "retrieve_law_tool":
        return "grade_documents"
    
    # Các tool khác (clarification) quay lại chatbot
    return "chatbot"

def grade_condition(state: AgentState) -> Literal["rewrite_query", "chatbot"]:
    """Sau khi Grade xong, quyết định xem có cần Rewrite không."""
    last_message = state["messages"][-1]
    retry = state.get("retry_count", 0)
    
    if "IRRELEVANT" in last_message.content:
        if retry < 2:
            return "rewrite_query"
        else:
            print("⚠️ [Agent] Đã thử tìm 2 lần vẫn không ra, bỏ cuộc.")
            return "chatbot"
    
    return "chatbot"

# ==========================================
# 5. Khởi tạo Graph
# ==========================================
graph_builder = StateGraph(AgentState)

graph_builder.add_node("chatbot", chatbot_node)
graph_builder.add_node("tools", ToolNode(tools))
graph_builder.add_node("grade_documents", grade_documents_node)
graph_builder.add_node("rewrite_query", rewrite_query_node)

# Bắt đầu
graph_builder.add_edge(START, "chatbot")

# Từ Chatbot
graph_builder.add_conditional_edges("chatbot", tools_condition)

# Từ Tools
graph_builder.add_conditional_edges("tools", after_tool_condition)

# Từ Grade
graph_builder.add_conditional_edges("grade_documents", grade_condition)

# Từ Rewrite -> Quay lại Chatbot (để chatbot đọc thông điệp và tự gọi lại Tool)
graph_builder.add_edge("rewrite_query", "chatbot")

graph = graph_builder.compile()

# ==========================================
# 6. Hàm Giao Tiếp
# ==========================================
def run_agent(query: str, chat_history: list = None) -> str:
    if chat_history is None:
        chat_history = []
        
    messages = chat_history + [HumanMessage(content=query)]
    
    # Gọi Graph với state khởi tạo
    final_state = graph.invoke(
        {"messages": messages, "retry_count": 0},
        config={"recursion_limit": 15} # Tăng limit để tránh lỗi quá nhiều bước
    )
    
    final_message = final_state["messages"][-1]
    
    # Xử lý format trả về của Gemini (List of dicts)
    content = final_message.content
    if isinstance(content, list):
        text_parts = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                text_parts.append(item.get("text", ""))
            elif isinstance(item, str):
                text_parts.append(item)
        content = "".join(text_parts)
    
    if "SYSTEM_REQUEST_CLARIFICATION:" in content:
        return content.split("SYSTEM_REQUEST_CLARIFICATION:")[1].strip()
        
    return content

def run_agent_stream(query: str, chat_history: list = None):
    """Giống như run_agent nhưng stream (yield) từng trạng thái của Graph để UI hiển thị."""
    if chat_history is None:
        chat_history = []
        
    messages = chat_history + [HumanMessage(content=query)]
    
    # Sử dụng graph.stream để trả về update sau mỗi Node
    for update in graph.stream(
        {"messages": messages, "retry_count": 0},
        config={"recursion_limit": 15},
        stream_mode="updates"
    ):
        yield update

if __name__ == "__main__":
    print("🤖 Bắt đầu test Phase 3 Agent...")
    
    q = "trẻ trâu nẹt pô phạt nhiêu"
    print(f"\nUser: {q}")
    print(f"Agent: {run_agent(q)}")
