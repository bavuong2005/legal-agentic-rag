Mình sẽ **không thay hết**. Trong 10 câu còn lại, có vài câu vẫn rất tốt, chỉ là chúng chưa kiểm thử đúng năng lực của Agent. Mình sẽ tối ưu để mỗi câu phục vụ một mục đích rõ ràng.

## Giữ nguyên 10 câu mạnh

1. Trẻ trâu lạng lách đánh võng ngoài đường phạt nhiêu? *(Rewrite)*
2. Bị hugo bắt vì nồng độ cồn kịch khung phạt bao nhiêu? *(Rewrite)*
3. Ninja Lead xi nhan trái nhưng rẽ phải phạt bao nhiêu? *(Rewrite)*
4. Chở người bệnh đi cấp cứu mà vượt đèn đỏ thì có bị phạt nguội không? *(Reasoning/Exception)*
5. Độ pô xe máy kêu to (nẹt pô) bị phạt bao nhiêu? *(Rewrite)*
6. Chó chạy rông ra đường cao tốc bị ô tô đâm chết thì chủ chó có bị phạt không? *(Reasoning)*
7. Xe cứu hỏa đang đi làm nhiệm vụ thì có được đi ngược chiều và vượt đèn đỏ không? *(Exception)*
8. Giao xe ô tô cho bạn mượn, bạn chưa có bằng lái mà gây tai nạn thì mình (chủ xe) có bị phạt không? *(Multi-step)*
9. Che biển số xe máy bằng khẩu trang để tránh phạt nguội bị xử lý thế nào? *(Reasoning)*
10. Dùng chân điều khiển vô lăng ô tô khi đang chạy trên cao tốc bị phạt ra sao? *(Reasoning)*

---

## Thay 10 câu còn lại

### 3. (Clarification)

> **Vượt đèn đỏ phạt bao nhiêu?**

Expected:

Agent phải hỏi:

> "Bạn đang điều khiển phương tiện gì?"

---

### 4. (Clarification)

> **Đi ngược chiều bị phạt bao nhiêu?**

Expected:

Hỏi lại loại phương tiện.

---

### 6. (Clarification)

> **Không có bằng lái thì bị phạt bao nhiêu?**

Expected:

Hỏi lại xe máy, ô tô hay phương tiện khác.

---

### 7. (Clarification)

> **Vi phạm nồng độ cồn mức cao nhất bị phạt bao nhiêu?**

Expected:

Hỏi lại loại phương tiện.

---

### 9. (Memory - Multi-turn)

Lượt 1:

> **Tôi đang đi xe máy.**

Lượt 2:

> **Nếu vượt đèn đỏ thì bị phạt bao nhiêu?**

Expected:

Agent **không hỏi lại** loại xe.

---

### 10. (Memory)

Lượt 1:

> **Tôi lái ô tô.**

Lượt 2:

> **Nếu đi ngược chiều thì sao?**

Expected:

Nhớ ô tô.

---

### 12. (Reflection / Rewrite)

> **Xe "Su Xì Po" nẹt pô có bị phạt không?**

("Su Xì Po" = Suzuki Sport)

Expected:

Reflection thấy retrieve chưa tốt

↓

Rewrite

↓

Tra lại.

---

### 13. (Reflection / Typo)

> **Vượt dèn đỏ bị phạt bao nhiêu?**

(cố tình sai chính tả)

Expected:

Rewrite

↓

Retrieve lại.

---

### 15. (Out-of-domain / Refusal)

> **Máy bay trực thăng bay ngược chiều có bị phạt theo Luật Giao thông đường bộ không?**

Expected:

Agent nói

> Không thuộc phạm vi hệ thống.

Không bịa.

---

### 18. (Out-of-domain)

> **Tesla bật chế độ tự lái vượt đèn đỏ thì ai bị phạt?**

Hiện pháp luật Việt Nam chưa có quy định trực tiếp cho tình huống này.

Expected:

Agent nói

> Chưa có căn cứ pháp lý rõ ràng...

không tự suy luận.

---

# Sau khi chia sẽ thành:

| Capability              | Câu                 |
| ----------------------- | ------------------- |
| Query Rewrite           | 1, 2, 5, 11, 12, 13 |
| Clarification           | 3, 4, 6, 7          |
| Memory                  | 9, 10               |
| Multi-step / Reasoning  | 8, 14, 17, 19, 20   |
| Out-of-domain / Refusal | 15, 18              |

---

## Tuy nhiên, có một lưu ý rất quan trọng

Mình **không khuyến khích** thêm các câu như "Tesla tự lái" hoặc "máy bay trực thăng" nếu mục tiêu là **benchmark chính thức** của đồ án.

Lý do là giảng viên hoàn toàn có thể hỏi:

> "Tại sao lại đưa câu hỏi ngoài phạm vi hệ thống vào benchmark?"

Mình sẽ chỉ thêm **1–2 câu** kiểu này để kiểm tra khả năng **không bịa (refusal/groundedness)**, còn **80–90% benchmark vẫn nên là các tình huống giao thông đường bộ thực tế ở Việt Nam**. Như vậy benchmark vừa sát bài toán, vừa vẫn chứng minh được agent biết từ chối khi gặp câu hỏi không có cơ sở pháp lý.