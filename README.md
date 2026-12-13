# ON SOCIAL PRO V14 — Catalogue, API, Pricing & Finance

## Các thay đổi V14
- Bỏ trang giới thiệu ngoài riêng biệt. Khách mở trang gốc sẽ vào thẳng danh mục dịch vụ; Đăng nhập/Đăng ký vẫn nằm trên thanh đầu trang.
- Thay danh mục cũ bằng danh mục dịch vụ quảng cáo chính thức, quản lý nội dung, phân tích và phát triển cộng đồng tự nguyện cho Facebook, Instagram, TikTok, Telegram.
- Migration một lần: ẩn dịch vụ catalog cũ (không xóa dữ liệu vì còn liên kết lịch sử đơn), tạo catalog mới. Các đơn cũ vẫn giữ tham chiếu.
- Mỗi nền tảng có trang chi tiết; danh sách dịch vụ nằm trong đúng ô chọn dịch vụ. Chọn mục nào mới mở chi tiết mục đó.
- Admin có khu vực quản lý nhà cung cấp API, token mã hóa phía máy chủ, ánh xạ dịch vụ/SERVER, giá nhập, giá niêm yết, min/max, công nợ.
- Bảng tài chính tính doanh thu, giá vốn và lợi nhuận gộp từ đơn được duyệt, loại trừ đơn đã hoàn tiền.
- Không ghi nhận nhà cung cấp là đã kết nối nếu chưa xác minh bằng tài liệu API và kiểm thử thực tế.

## Giới hạn triển khai
- Không triển khai dịch vụ tạo lượt thích, theo dõi, bình luận, chia sẻ, lượt xem hoặc thành viên giả. Catalog thay thế bằng quảng cáo chính thức, creator campaigns, quản lý nội dung, phân tích và tăng trưởng cộng đồng thật.
- Cấu hình API hiện lưu thông tin bảo mật; chưa tự gửi tác vụ tới nhà cung cấp nếu chưa viết adapter theo tài liệu API và kiểm thử.
- OTP SMS cần nhà cung cấp SMS riêng.

## Triển khai
- Build: `pip install -r requirements.txt`
- Start: `gunicorn app:app`
- Thiết lập `SECRET_KEY` mạnh và persistent disk cho SQLite hoặc chuyển sang PostgreSQL.
- Sao lưu cơ sở dữ liệu trước khi nâng cấp. Đổi mật khẩu Admin mặc định ngay sau lần đăng nhập đầu tiên.

## Kiểm thử
- Chạy `python -m py_compile app.py`.
- Kiểm tra render template bằng Flask test client sau khi cài `requirements.txt`.
- Kiểm thử staging các luồng đăng nhập, nạp tiền, số dư, đặt yêu cầu, duyệt, hoàn tiền và báo cáo trước khi đưa production.

## V15 — cập nhật danh mục và biểu mẫu yêu cầu
- Thay danh mục V14 bằng danh mục V15 gồm 36 dịch vụ quảng cáo, nội dung, chăm sóc và phân tích cộng đồng hợp lệ cho Facebook, Instagram, TikTok và Telegram.
- Danh mục cũ được ẩn (không xóa bản ghi lịch sử đơn hàng). Khi triển khai, migration V15 tự chạy một lần trên database hiện tại.
- Mỗi dịch vụ có trang chọn riêng, server/giá/giới hạn do Admin cấu hình, xem tạm tính theo số lượng, ghi chú yêu cầu và xác nhận trước khi gửi.
- Các yêu cầu chờ Admin duyệt; V15 không kết nối hoặc tự động gửi đơn đến nhà cung cấp. Giá mặc định là 0 cho tới khi Admin cấu hình giá và server.
