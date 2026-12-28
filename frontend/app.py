"""Streamlit UI sharing QAService with CLI and benchmarks."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import streamlit as st
from backend.contracts import QueryRequest
from backend.service import QAService
from backend.quiz import make_quiz

st.set_page_config(page_title="RoadLawQA", page_icon="⚖️")
st.title("RoadLawQA")
st.caption("Tra cứu snapshot ba văn bản giao thông năm 2024. Xem nguồn để đối chiếu hiệu lực.")


@st.cache_resource
def service():
    return QAService()


try:
    engine = service()
except Exception:
    st.error("Không thể nạp corpus hoặc index. Kiểm tra manifest, phiên index và cấu hình retriever.")
    st.stop()
st.caption("Corpus " + engine.retriever.corpus.version[:16])
mode = st.sidebar.selectbox("Chế độ", ["search", "linear", "bounded"])
k = st.sidebar.slider("Số đoạn", 1, 15, 5)
if st.sidebar.button("Xóa hội thoại"):
    st.session_state.messages = []
if "messages" not in st.session_state:
    st.session_state.messages = []

chat, quiz = st.tabs(["Tra cứu và hỏi đáp", "Trắc nghiệm"])


def show(result):
    st.text(result["text"])
    st.caption(result["status"] + " · request " + result["request_id"])
    for e in result["evidence"]:
        with st.expander(e["citation"]):
            st.text(e["quote"])
            st.link_button("Văn bản chính thức", e["official_url"])
            st.caption(e["chunk_id"])


with chat:
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            if "result" in message:
                show(message["result"])
            else:
                st.text(message["content"])
    question = st.chat_input("Nhập câu hỏi", max_chars=2000)
    if question and question.strip():
        history = [
            {"role": m["role"], "content": m["content"][:2000]} for m in st.session_state.messages[-8:]
        ]
        result = engine.query(QueryRequest(question=question, k=k, mode=mode, history=history))
        st.session_state.messages.extend(
            [
                {"role": "user", "content": question},
                {"role": "assistant", "content": result.text, "result": result.model_dump()},
            ]
        )
        st.rerun()

with quiz:
    topic = st.text_input("Chủ đề", max_chars=2000)
    random_mode = st.checkbox("Ngẫu nhiên")
    count = st.number_input("Số câu", 1, 20, 3)
    if st.button("Tạo đề"):
        try:
            st.session_state.quiz = make_quiz(topic, count, random_mode)
            if not st.session_state.quiz:
                st.info("Chưa tìm thấy căn cứ cho chủ đề này. Hãy đổi chủ đề hoặc chọn ngẫu nhiên.")
        except Exception:
            st.session_state.quiz = []
            st.error("Chưa tạo được đề. Kiểm tra extra generation, key và model.")
    for i, q in enumerate(st.session_state.get("quiz", [])):
        st.text(q["question"])
        choice = st.radio(
            "Chọn đáp án",
            list(q["options"]),
            index=None,
            format_func=lambda x, q=q: x + ". " + q["options"][x],
            key=f"quiz-{i}-{q['question']}",
        )
        if choice:
            st.text("Đúng" if choice == q["correct_answer"] else "Đáp án " + q["correct_answer"])
            st.text(q["explanation"])
            st.caption(q["citation"])
