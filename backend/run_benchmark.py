# -*- coding: utf-8 -*-
"""
Script chạy Benchmark tự động cho Agentic RAG
Có tích hợp tính năng xoay vòng (Auto-Rotate) API Key khi bị giới hạn Quota.
"""

import os
import time
import pandas as pd
import importlib
import backend.agent
from tqdm import tqdm

ENV_PATH = ".env"
INPUT_EXCEL = "data/benchmark/groundtruth-50questions-RoadLawQA.xlsx"
OUTPUT_EXCEL = "data/benchmark/agent_benchmark_results.xlsx"

def rotate_api_key() -> bool:
    """
    Đọc file .env, comment key hiện tại và uncomment key tiếp theo.
    Cập nhật os.environ và reload lại module agent để nhận key mới.
    """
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
    
    # Tìm key dự bị tiếp theo (ưu tiên tìm từ dưới dòng active_idx trở đi)
    next_idx = -1
    for i in range(active_idx + 1, len(lines)):
        if lines[i].strip().startswith("# GEMINI_API_KEY="):
            next_idx = i
            break
            
    # Nếu đi đến cuối file mà không có, thì quay lại tìm từ đầu file
    if next_idx == -1:
        for i in range(0, active_idx):
            if lines[i].strip().startswith("# GEMINI_API_KEY="):
                next_idx = i
                break
                
    if next_idx == -1:
        print("❌ Hết sạch API Key dự phòng rồi bạn ơi!")
        return False
        
    # Bật key mới
    lines[next_idx] = lines[next_idx].replace("# GEMINI_API_KEY=", "GEMINI_API_KEY=", 1)
    
    # Lưu lại file
    with open(ENV_PATH, "w", encoding="utf-8") as f:
        f.writelines(lines)
        
    new_key = lines[next_idx].split("=")[1].strip()
    print(f"\n🔄 [API ROTATION] Đã chuyển sang API Key mới (tận cùng là ...{new_key[-4:]})")
    
    # Áp đặt key mới vào môi trường hiện tại
    os.environ["GEMINI_API_KEY"] = new_key
    
    # Reload lại module agent để LangChain/Gemini nhận diện token mới
    importlib.reload(backend.agent)
    print("✅ Đã khởi tạo lại hệ thống Agent với token mới!\n")
    return True


def run_benchmark():
    # Ưu tiên đọc file kết quả chạy dở (nếu có) để giữ lại các câu đã làm xong
    if os.path.exists(OUTPUT_EXCEL):
        print("📥 Đang đọc file kết quả chạy dở...")
        try:
            df = pd.read_excel(OUTPUT_EXCEL)
        except Exception as e:
            print(f"❌ Lỗi đọc file Excel: {e}")
            return
    else:
        print("📥 Đang đọc file gốc...")
        try:
            df = pd.read_excel(INPUT_EXCEL)
        except Exception as e:
            print(f"❌ Lỗi đọc file Excel: {e}")
            return

    # Nếu file chưa có cột Model_answer thì tạo mới
    if "Model_answer" not in df.columns:
        df["Model_answer"] = ""

    # Hỏi người dùng muốn chạy từ câu nào
    start_idx_str = input(f"Bạn muốn bắt đầu chạy từ câu số mấy? (Nhập từ 1 đến {len(df)}): ")
    try:
        start_index = int(start_idx_str) - 1
        if start_index < 0: start_index = 0
    except ValueError:
        start_index = 0

    print(f"🚀 Bắt đầu Benchmark từ câu số {start_index + 1}...\n")
    
    for index, row in tqdm(df.iterrows(), total=len(df), desc="Chạy Agent"):
        if index < start_index:
            continue
            
        question = row.get("Question", "")
        if pd.isna(question) or not str(question).strip():
            continue
            
        question = str(question).strip()
        
        # Bắt đầu vòng lặp Retry (nếu bị lỗi quota)
        max_retries = 3
        for attempt in range(max_retries):
            try:
                # Gọi Agent (dùng namespace đầy đủ để đảm bảo gọi bản mới nhất sau khi reload)
                answer = backend.agent.run_agent(question)
                
                # Lưu câu trả lời
                df.at[index, "Model_answer"] = str(answer)
                break  # Thoát vòng lặp retry nếu thành công
                
            except Exception as e:
                err_msg = str(e).lower()
                if "429" in err_msg or "exhausted" in err_msg or "quota" in err_msg:
                    print(f"\n⚠️ Lỗi Quota ở câu {index + 1}: '{question}'")
                    success = rotate_api_key()
                    if not success:
                        print("⛔ Không thể xoay vòng Key. Dừng benchmark.")
                        # Vẫn ráng lưu kết quả những câu đã chạy
                        df.to_excel(OUTPUT_EXCEL, index=False)
                        return
                    time.sleep(2) # Nghỉ 2s trước khi thử lại
                else:
                    print(f"\n❌ Lỗi hệ thống ở câu {index + 1}: {e}")
                    df.at[index, "Model_answer"] = f"ERROR: {e}"
                    break
                    
    # Lưu file
    print("\n💾 Đang xuất file kết quả...")
    df.to_excel(OUTPUT_EXCEL, index=False)
    print(f"🎉 Hoàn thành! Mở file {OUTPUT_EXCEL} để chấm điểm nhé.")

if __name__ == "__main__":
    run_benchmark()
