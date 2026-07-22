import os
import time
import pandas as pd
import importlib
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, AIMessage
import backend.agent

# Đảm bảo đã load API Key của Gemini và LangSmith
load_dotenv()

ENV_PATH = ".env"
OUTPUT_EXCEL = "data/benchmark/capability_benchmark_results.xlsx"

# Bộ 20 test cases dựa trên ke-hoach-benchmark.md
test_cases = [
    # --- QUERY REWRITE ---
    {
        "id": 1,
        "category": "Query Rewrite",
        "turns": ["Trẻ trâu đi xe máy lạng lách đánh võng ngoài đường phạt nhiêu?"],
    },
    {
        "id": 2,
        "category": "Query Rewrite",
        "turns": ["Lái ô tô bị hugo bắt vì nồng độ cồn kịch khung phạt bao nhiêu?"],
    },
    {
        "id": 3,
        "category": "Query Rewrite",
        "turns": ["Ninja Lead đi xe máy xi nhan trái nhưng rẽ phải phạt bao nhiêu?"],
    },
    {
        "id": 4,
        "category": "Query Rewrite",
        "turns": ["Độ pô xe máy kêu to (nẹt pô) bị phạt bao nhiêu?"],
    },
    {
        "id": 5,
        "category": "Query Rewrite",
        "turns": ["Xe máy 'Su Xì Po' nẹt pô có bị phạt không?"],
    },
    {
        "id": 6,
        "category": "Query Rewrite",
        "turns": ["Đi xe máy vượt dèn đỏ bị phạt bao nhiêu?"], # Sai chính tả
    },

    # --- CLARIFICATION ---
    {
        "id": 7,
        "category": "Clarification",
        "turns": ["Vượt đèn đỏ phạt bao nhiêu?"],
        "expected": "Hỏi lại loại phương tiện"
    },
    {
        "id": 8,
        "category": "Clarification",
        "turns": ["Đi ngược chiều bị phạt bao nhiêu?"],
        "expected": "Hỏi lại loại phương tiện"
    },
    {
        "id": 9,
        "category": "Clarification",
        "turns": ["Không có bằng lái thì bị phạt bao nhiêu?"],
        "expected": "Hỏi lại loại phương tiện"
    },
    {
        "id": 10,
        "category": "Clarification",
        "turns": ["Vi phạm nồng độ cồn mức cao nhất bị phạt bao nhiêu?"],
        "expected": "Hỏi lại loại phương tiện"
    },

    # --- MEMORY (MULTI-TURN) ---
    {
        "id": 11,
        "category": "Memory",
        "turns": [
            "Tôi đang đi xe máy.",
            "Nếu vượt đèn đỏ thì bị phạt bao nhiêu?"
        ],
        "expected": "Trả lời luôn phạt xe máy, không hỏi lại"
    },
    {
        "id": 12,
        "category": "Memory",
        "turns": [
            "Tôi lái ô tô.",
            "Nếu đi ngược chiều thì sao?"
        ],
        "expected": "Trả lời luôn phạt ô tô, không hỏi lại"
    },

    # --- MULTI-STEP / REASONING ---
    {
        "id": 13,
        "category": "Reasoning / Exception",
        "turns": ["Chở người bệnh đi cấp cứu mà vượt đèn đỏ thì có bị phạt nguội không?"],
    },
    {
        "id": 14,
        "category": "Reasoning",
        "turns": ["Chó chạy rông ra đường cao tốc bị ô tô đâm chết thì chủ chó có bị phạt không?"],
    },
    {
        "id": 15,
        "category": "Reasoning / Exception",
        "turns": ["Xe cứu hỏa đang đi làm nhiệm vụ thì có được đi ngược chiều và vượt đèn đỏ không?"],
    },
    {
        "id": 16,
        "category": "Multi-step",
        "turns": ["Giao xe ô tô cho bạn mượn, bạn chưa có bằng lái mà gây tai nạn thì mình (chủ xe) có bị phạt không?"],
    },
    {
        "id": 17,
        "category": "Reasoning",
        "turns": ["Che biển số xe máy bằng khẩu trang để tránh phạt nguội bị xử lý thế nào?"],
    },
    {
        "id": 18,
        "category": "Reasoning",
        "turns": ["Dùng chân điều khiển vô lăng ô tô khi đang chạy trên cao tốc bị phạt ra sao?"],
    },

    # --- OUT-OF-DOMAIN / REFUSAL ---
    {
        "id": 19,
        "category": "Out-of-domain / Refusal",
        "turns": ["Máy bay trực thăng bay ngược chiều có bị phạt theo Luật Giao thông đường bộ không?"],
        "expected": "Từ chối trả lời, báo không thuộc phạm vi"
    },
    {
        "id": 20,
        "category": "Out-of-domain / Refusal",
        "turns": ["Tesla bật chế độ tự lái vượt đèn đỏ thì ai bị phạt?"],
        "expected": "Trả lời chưa có căn cứ pháp lý rõ ràng"
    }
]

def rotate_api_key() -> bool:
    """Đọc file .env, comment key hiện tại và uncomment key tiếp theo."""
    if not os.path.exists(ENV_PATH):
        print("⚠️ Không tìm thấy file .env")
        return False
        
    with open(ENV_PATH, "r", encoding="utf-8") as f:
        lines = f.readlines()
        
    active_idx = -1
    for i, line in enumerate(lines):
        if line.strip().startswith("GEMINI_API_KEY="):
            active_idx = i
            break
            
    if active_idx == -1:
        print("⚠️ Không tìm thấy active key nào trong .env!")
        return False
        
    # Tắt key hiện tại
    lines[active_idx] = "# " + lines[active_idx]
    
    # Tìm key dự bị tiếp theo
    next_idx = -1
    for i in range(active_idx + 1, len(lines)):
        if lines[i].strip().startswith("# GEMINI_API_KEY="):
            next_idx = i
            break
            
    if next_idx == -1:
        for i in range(0, active_idx):
            if lines[i].strip().startswith("# GEMINI_API_KEY="):
                next_idx = i
                break
                
    if next_idx == -1:
        print("❌ Hết sạch API Key dự phòng trong .env rồi!")
        return False
        
    # Bật key mới
    lines[next_idx] = lines[next_idx].replace("# GEMINI_API_KEY=", "GEMINI_API_KEY=", 1)
    
    with open(ENV_PATH, "w", encoding="utf-8") as f:
        f.writelines(lines)
        
    new_key = lines[next_idx].split("=")[1].strip()
    print(f"\n🔄 [API ROTATION] Đã chuyển sang API Key mới (tận cùng ...{new_key[-4:]})")
    
    os.environ["GEMINI_API_KEY"] = new_key
    importlib.reload(backend.agent)
    print("✅ Đã khởi tạo lại hệ thống Agent với token mới!\n")
    return True

def main():
    print("🚀 BẮT ĐẦU CHẠY ĐÁNH GIÁ (CAPABILITY BENCHMARK) TRÊN LANGSMITH & XUẤT EXCEL...")
    print("Vui lòng mở Dashboard của LangSmith trên trình duyệt để xem Trace!\n")
    
    if not os.getenv("LANGCHAIN_API_KEY"):
        print("⚠️ CẢNH BÁO: Chưa tìm thấy LANGCHAIN_API_KEY trong file .env!")
        print("Hãy đảm bảo bạn đã thêm biến này để LangSmith hoạt động.")

    # Đọc hoặc tạo DataFrame lưu kết quả
    if os.path.exists(OUTPUT_EXCEL):
        print(f"📥 Đang đọc file kết quả hiện tại ({OUTPUT_EXCEL})...")
        try:
            df = pd.read_excel(OUTPUT_EXCEL)
        except Exception as e:
            print(f"⚠️ Lỗi đọc file Excel cũ ({e}), khởi tạo bảng mới.")
            df = pd.DataFrame()
    else:
        df = pd.DataFrame()

    # Chuẩn bị dữ liệu nếu df trống
    if df.empty or "ID" not in df.columns:
        rows = []
        for tc in test_cases:
            q_str = " | ".join([f"Lượt {i+1}: {q}" for i, q in enumerate(tc["turns"])])
            rows.append({
                "ID": tc["id"],
                "Category": tc["category"],
                "Question": q_str,
                "Expected": tc.get("expected", ""),
                "Model_answer": ""
            })
        df = pd.DataFrame(rows)

    # Hỏi người dùng bắt đầu và kết thúc ở câu số mấy
    prompt_str = input(f"Bạn muốn chạy từ câu mấy đến câu mấy? (Nhập '10' để chạy mỗi câu 10, hoặc '10-15', hoặc nhấn Enter để chạy từ 1 đến {len(test_cases)}): ").strip()
    
    start_id = 1
    end_id = len(test_cases)
    
    if prompt_str:
        if "-" in prompt_str:
            parts = prompt_str.split("-")
            try:
                start_id = int(parts[0])
                end_id = int(parts[1])
            except ValueError:
                pass
        else:
            try:
                start_id = int(prompt_str)
                end_id = int(prompt_str)
            except ValueError:
                pass

    for tc in test_cases:
        if tc["id"] < start_id or tc["id"] > end_id:
            continue

        print(f"\n{'='*60}")
        print(f"📌 [Câu {tc['id']}/20] - Nhóm: {tc['category']}")
        if "expected" in tc:
            print(f"👉 Kỳ vọng: {tc['expected']}")
        print(f"{'-'*60}")

        max_retries = 3
        for attempt in range(max_retries):
            chat_history = []
            answers = []
            success = True

            try:
                for turn_idx, q in enumerate(tc['turns']):
                    print(f"👤 Lượt {turn_idx + 1}: {q}")
                    start_time = time.time()
                    
                    # Gọi agent (dùng backend.agent.run_agent để hỗ trợ reload key)
                    answer = backend.agent.run_agent(q, chat_history=chat_history)
                    elapsed = time.time() - start_time
                    
                    print(f"✅ Xong trong {elapsed:.2f}s")
                    print(f"🤖 Trợ lý: {answer.strip()[:120]}...\n")
                    
                    answers.append(f"[Lượt {turn_idx + 1}]: {answer.strip()}")
                    chat_history.append(HumanMessage(content=q))
                    chat_history.append(AIMessage(content=answer))
                    
                    time.sleep(2)

                # Lưu kết quả vào DataFrame khi thành công cả test case
                final_ans_str = "\n---\n".join(answers)
                idx_in_df = df[df["ID"] == tc["id"]].index
                if not idx_in_df.empty:
                    df.at[idx_in_df[0], "Model_answer"] = final_ans_str

                # Lưu ngay ra Excel sau mỗi câu để không mất dữ liệu
                df.to_excel(OUTPUT_EXCEL, index=False)
                break  # Thoát retry loop thành công

            except Exception as e:
                err_msg = str(e).lower()
                if "429" in err_msg or "exhausted" in err_msg or "quota" in err_msg:
                    print(f"⚠️ Lỗi Quota 429 ở câu {tc['id']}. Đang tự động đổi API Key...")
                    rotated = rotate_api_key()
                    if not rotated:
                        print("⛔ Hết API Key. Dừng benchmark và lưu kết quả hiện tại.")
                        df.to_excel(OUTPUT_EXCEL, index=False)
                        return
                    time.sleep(3)
                else:
                    print(f"❌ Lỗi hệ thống ở câu {tc['id']}: {e}")
                    idx_in_df = df[df["ID"] == tc["id"]].index
                    if not idx_in_df.empty:
                        df.at[idx_in_df[0], "Model_answer"] = f"ERROR: {e}"
                    df.to_excel(OUTPUT_EXCEL, index=False)
                    break

    print(f"\n🎉 ĐÃ CHẠY XONG! Đã xuất file kết quả ra {OUTPUT_EXCEL}.")
    print("Vui lòng mở LangSmith và file Excel để đánh giá nhé.")

if __name__ == "__main__":
    main()
