# RoadLawQA

Tra cứu tiếng Việt trên snapshot Luật 35/2024/QH15, Luật 36/2024/QH15 và Nghị định 168/2024/NĐ-CP. Bản mặc định chạy BM25/PyVi trên CPU, trả đoạn có breadcrumb điều/khoản, chunk ID và URL nguồn chính thức. Metadata hiệu lực chung được lưu trong manifest. Bản ký và toàn bộ sửa đổi chưa được đối chiếu, nên ứng dụng giới hạn câu trả lời về hiệu lực theo ngày.

![RoadLawQA · giao diện tra cứu với sổ căn cứ và thư viện](web/preview.webp)

## Chạy web workspace

Cần Python 3.11 hoặc 3.12, uv, Node.js 22.12+ và npm. Chạy từ root:

```powershell
uv sync --frozen --extra api --extra generation --extra agent --extra eval --group dev
npm --prefix web ci
npm --prefix web run build
uv run --no-sync uvicorn backend.api:app --host 127.0.0.1 --port 8000
```

Mở [RoadLawQA](http://127.0.0.1:8000). Chọn **Kết cấu hạ tầng đường bộ**, nhấn một căn cứ trong kết quả rồi chọn **Đọc điều khoản**. Cùng một máy chủ phục vụ React và API. Search và thư viện chạy trên CPU, dùng được khi thiếu key. Để dùng hỏi đáp, tác tử và quiz, đặt `GEMINI_API_KEY`, `GEMINI_MODEL` ở `.env` tại root. Các lượt sinh gửi nội dung liên quan đến Gemini và có thể phát sinh phí.

**Khi phát triển.** Chạy Uvicorn như trên, thêm `--reload` nếu sửa Python. Ở terminal thứ hai chạy `npm --prefix web run dev`, mở địa chỉ Vite in ra (mặc định 5173). Vite chuyển tiếp `/api` tới cổng 8000. Với bản build, cần build trước khi khởi động Uvicorn để server mount thư mục `web/dist`. [OpenAPI](http://127.0.0.1:8000/docs) · [Phiên corpus đang phục vụ](http://127.0.0.1:8000/api/v1/health).

**Dữ liệu phiên.** Nút **Cuộc trò chuyện mới** giữ phiên trước trong sidebar. **Cài đặt → Xóa tất cả hội thoại** xóa lịch sử trong bộ nhớ tab; tải lại trang cũng xóa lịch sử. Trình duyệt chỉ ghi lựa chọn sáng/tối vào localStorage. Client gửi tối đa 8 tin lịch sử trong mỗi request QA. Inspector mở theo từng kết quả.

### CLI và Streamlit dự phòng

```powershell
uv run --no-sync python -X utf8 -m backend.clean_and_split --verify
uv run --no-sync python -X utf8 -m backend.rag_qa --mode search --k 1 --question "Điều 1 Luật Đường bộ"
uv run --no-sync streamlit run frontend/app.py --server.address 127.0.0.1
```

Máy Windows hạn chế quyền cache có thể thêm `--cache-dir .cache/uv` vào lệnh uv. Kết quả search là đoạn tìm thấy trong snapshot, người dùng mở URL nguồn để đối chiếu. UI có slider k, history riêng theo session và nút xóa.

## Sinh QA và trắc nghiệm

```powershell
uv sync --frozen --extra api --extra generation --extra agent --extra eval --group dev
# Copy .env.example to .env and fill GEMINI_API_KEY.
# GEMINI_MODEL=gemini-3.5-flash-lite has been verified on this account.
uv run --no-sync python -X utf8 -m backend.rag_qa --mode linear --question "Xe máy vượt đèn đỏ?"
uv run --no-sync python -X utf8 -m backend.rag_qa --mode bounded --question "Vượt đèn đỏ phạt bao nhiêu?"
uv run --no-sync python -X utf8 -m backend.rag_quiz "đèn tín hiệu" --num-questions 3
```

Linear retrieval một lần rồi finalizer structured. Bounded dùng LangGraph có route, assess và tối đa một lần viết lại query, hai retrieval, ba logical generation calls. Runtime kiểm ID/quote và số liệu theo heuristic có chuẩn hóa dấu phân cách hàng nghìn, số 0 đầu và tham chiếu metadata, còn độ đúng ngữ nghĩa cần chấm. Ngoại lệ provider trả unavailable, thiếu căn cứ trả insufficient_evidence. Quiz lấy cùng evidence và kiểm schema/ID. Gemini API thật đã được kiểm chứng với gemini-3.5-flash-lite. Cấu hình được đọc từ .env tại root khi tạo provider, biến môi trường ưu tiên hơn file. Hai nhóm canary sau audit đạt status mong đợi ở 6/8 ca, gồm QA đích danh căn cứ, hỏi rõ, dùng dữ kiện phương tiện từ history và từ chối ngoài phạm vi. Hai ca định nghĩa tự nhiên vẫn thiếu evidence; chất lượng pháp lý toàn diện chưa được chấm độc lập. Test sử dụng scripted provider ở ranh giới mạng, runtime luôn gọi SDK thật.

Finalizer dùng SDK đếm chính JSON evidence (ID, citation, quote) trước khi gửi, budget 4.000 token. Prompt của node assess, lịch sử và instruction được tính riêng khi model báo usage. Counter là request mạng bổ sung, `max-api-calls` hiện đếm generate calls. Chưa có trần tiền tự động hoặc retry transport ứng dụng. SDK retry tắt, lỗi tạm thời trả unavailable để chạy lại có kiểm soát.

## Dense tùy chọn

```powershell
uv sync --frozen --extra api --extra full --extra eval --group dev
uv run --no-sync python -m backend.build_index --build --revision <immutable-hugging-face-commit>
uv run --no-sync python -m backend.build_index --verify --version <printed-version>
$env:INDEX_VERSION = "<printed-version>"
$env:RETRIEVER = "rrf"
uv run --no-sync streamlit run frontend/app.py --server.address 127.0.0.1
```

Builder lưu matrix, ID và manifest, runtime encoder đọc cache local. Dùng commit SHA Hugging Face 40 ký tự đã rà mã encoder. Sau thay đổi hash corpus trong audit, index của phiên cũ cần build lại. Các biến RETRIEVER, INDEX_VERSION, DENSE_BACKEND, WEAVIATE_HOST và RERANK được đọc từ môi trường process. .env tự động nạp cho hai biến Gemini. Có thể chọn `bm25`, `dense`, `rrf`, `hybrid-alpha`. Exact dense là backend runtime hiện tại. `--weaviate` ở builder ghi và xác minh candidate DB bằng tập ID, cần dịch vụ DB sẵn. Candidate lỗi không thay cấu hình đang dùng. Đổi INDEX_VERSION và restart để đổi phiên hoặc rollback.

Dense weights, BGE rerank và Weaviate chưa được benchmark hoặc kiểm chứng end-to-end. Retriever có điểm tiêm reranker, runtime có loader BGE qua RERANK=on và RERANKER_REVISION (weights phải có trong cache), near-vector qua DENSE_BACKEND=weaviate. Cả hai nhánh chưa được kiểm bằng model/DB thật. Không coi các phần này là acceptance đã hoàn thành. Đọc chi tiết trong [implementation log](docs/IMPLEMENTATION_LOG.md).

## Evaluation và test

```powershell
uv run --no-sync pytest -q
uv run --no-sync ruff check backend frontend evaluation tests
uv run --no-sync python -m evaluation.run --dataset legacy --mode search --split dev --tokenizer pyvi --timing-repeats 3
uv run --no-sync python -m evaluation.run --dataset legacy --mode search --split dev --tokenizer whitespace --timing-repeats 3
```

50 case gold-only đã import. 15 câu đầu có nhãn căn cứ đối chiếu với snapshot bởi implementation agent, chưa có reviewer pháp lý độc lập. 35 câu còn lại needs_review. Không chạy lại importer đè lên nhãn đã duyệt trừ khi có chủ đích. Report ghi số câu có nhãn và QA luôn ungraded đến khi có phiếu chấm.

Trong audit, mỗi tokenizer trả kết quả cho 50/50 câu. Trên 15 câu có nhãn, cả hai đạt coverage@5 bằng 0,80 và đủ mọi nhóm căn cứ ở 11/15 câu. Coverage@20 lần lượt 0,9333 với PyVi và 0,80 với whitespace. Xem [thứ hạng từng câu và mẫu timing](evaluation/reports/final-audit/lexical.json).

Runner lưu manifest, code hash, lock hash, dataset hash, corpus version và case artifact trong `artifacts/runs/`. `--run-id` dùng resume với manifest tương thích. Thử live QA cần `--mode linear|bounded --max-api-calls N`, tự ước tính ngân sách token/tiền trước khi chạy. Ngân sách generate được đặt chỗ trên đĩa trước khi gửi và dùng tiếp khi resume cùng run. ID retrieval, context sau đóng gói và nguồn thực trích được ghi riêng. Gold không được gửi model. Tập holdout mới và đánh giá multi-rater còn chờ.

## Docker

```powershell
docker compose -f docker/docker-compose.yml up --build app
```

Workspace mở ở cổng 8000 trên loopback. Để truyền hai biến Gemini cho Compose, thêm `--env-file .env` trước `-f` nếu file đã được cấu hình. Để mở giao diện Streamlit dự phòng, chạy `docker compose -f docker/docker-compose.yml --profile fallback up --build streamlit` và mở cổng 8501. DB tùy chọn:

```powershell
docker compose -f docker/docker-compose.yml --profile full up -d weaviate
```

DB ở mạng Compose, builder chạy cùng mạng hoặc cấu hình override port 127.0.0.1 để debug trên host. Không xóa volume khi cần giữ index. Docker daemon chưa chạy ở môi trường kiểm chứng, nên image build và DB integration còn chờ. CI hiện chạy CPU/unit/service/UI, chưa có DB service job.

## Cấu trúc và tài liệu

`web/` chứa React workspace, `backend/api.py` cung cấp HTTP cho cùng service mà CLI và Streamlit trong `frontend/` sử dụng. `evaluation/` giữ dataset, metric và runner. `tests/` kiểm service, API, corpus và fallback. `web/tests/` kiểm các hành trình trình duyệt. `data/raw/` và workbook gốc giữ provenance.

[Thiết kế frontend](docs/FRONTEND_DESIGN.md) · [Triển khai, test và giới hạn](docs/FRONTEND_IMPLEMENTATION_REPORT.md) · [Final audit trước migration](docs/FINAL_AUDIT_REPORT.md) · [Kế hoạch](docs/PROJECT_UPGRADE_PLAN.md) · [Technical Handbook](docs/PROJECT_TECHNICAL_HANDBOOK.md) · [Engineering Handbook](docs/PROJECT_ENGINEERING_HANDBOOK.md) · [Interview Bank](docs/PROJECT_INTERVIEW_BANK.md) · [Nhật ký](docs/IMPLEMENTATION_LOG.md)

![Demo lịch sử](demo.gif)

GIF và bản HTML giáo trình là hiện vật trước final audit. Bản Markdown phản ánh implementation sau audit. Quyền phân phối code, ảnh và dữ liệu cần được chủ repository xác nhận trước khi thêm LICENSE.

## Kiểm tra Gemini live có ngân sách

```powershell
uv run --no-sync python -m evaluation.canary --max-api-calls 12
uv run --no-sync python -m evaluation.canary --max-api-calls 3 --case explicit_penalty --skip-quiz
```

Canary ghi resolved model, từng lần generate/count-token, usage và kết quả vào evaluation/reports/canary-*/results.json. Test suite mặc định chạy offline. Status match chỉ đo hành vi, chưa thay thế chấm nội dung pháp lý. Hai nhóm canary trên cùng bản mã đã kiểm đủ 8 tình huống và quiz 2 câu. [Nhóm định nghĩa, chế tài, thời điểm và quiz](evaluation/reports/canary-20261129-223706/results.json) · [Nhóm hội thoại](evaluation/reports/canary-20261129-223851/results.json). Giá trị input/output token thực đo có trong report. Chi phí USD trong report là ước tính theo bảng giá Standard đã ghi ngày, hóa đơn phụ thuộc tier tài khoản.
