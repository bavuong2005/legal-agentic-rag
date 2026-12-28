"""Structured quiz instruction shared by all entry points."""

QUIZ_PROMPT = (
    "Tạo đúng {num_questions} câu hỏi dựa trên evidence. Mỗi câu có đúng A B C D, "
    "một đáp án đúng và giải thích với chunk_id trong dữ liệu.\n{context}"
)
