# ON SOCIAL PRO V10.2 — Refund & Admin Balance

## Cập nhật
- Bổ sung quy trình yêu cầu hoàn tiền từ trang Tài khoản cho đơn đã được Admin duyệt.
- Admin có tab riêng để xem lý do, duyệt hoặc từ chối yêu cầu hoàn tiền.
- Duyệt hoàn tiền sẽ cộng lại đúng số tiền vào số dư và ghi một dòng vào sổ ledger; đơn chuyển trạng thái `refunded`.
- Mỗi đơn chỉ tạo được một yêu cầu hoàn tiền (ràng buộc UNIQUE theo order_id); xử lý dùng transaction để tránh duyệt trùng.
- Admin có thể chọn Cộng tiền hoặc Trừ tiền theo từng thành viên, nhập số tiền dương và bắt buộc ghi lý do. Không cho phép trừ vượt số dư. Mọi điều chỉnh đều ghi lịch sử.
- Bổ sung giao diện trắng, bảng rõ nét, thẻ quản trị và biểu mẫu tối ưu cho điện thoại.

## Chạy trên Render
- Build: `pip install -r requirements.txt`
- Start: `gunicorn app:app`
- Thiết lập `SECRET_KEY` trong Environment.
- Dùng persistent disk hoặc PostgreSQL phù hợp để bảo toàn SQLite/database khi deploy.
- Sao lưu database trước khi cập nhật. `init_db()` sẽ tự tạo bảng `refund_requests` khi ứng dụng khởi động.

## Lưu ý kiểm thử
Mã Python đã được kiểm tra cú pháp. Môi trường đóng gói hiện không có Flask và không truy cập được package index nên chưa thể chạy Flask test client hoặc xác nhận giao diện trên Render. Cần triển khai staging để kiểm thử đăng nhập, cộng/trừ tiền, yêu cầu hoàn tiền, duyệt hoàn tiền và lịch sử số dư trước khi cập nhật website thật.

Các cấu hình API vẫn chỉ là nơi lưu cấu hình; không có nhà cung cấp nào được xác minh hoặc gửi đơn tự động. Không tích hợp phân phối tương tác nhân tạo.
