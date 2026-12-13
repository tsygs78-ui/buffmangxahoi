# ON SOCIAL PRO V13 — Service Pricing, Provider API & Finance

## Bản dựng dựa trên V10.2
Giữ lại ứng dụng Flask và các luồng hiện có của V10.2: tài khoản, số dư, nạp tiền chờ Admin duyệt, danh mục dịch vụ, đơn hàng chờ duyệt, quảng cáo, App/Web, Telegram báo giá, quản trị, sổ giao dịch và yêu cầu hoàn tiền.

## Bản cập nhật V13 (từ V12)
- Danh mục từng nền tảng dùng một ô chọn dịch vụ; chọn dịch vụ mới hiển thị chi tiết tương ứng.
- Bổ sung cấu hình nhiều máy chủ/gói theo từng dịch vụ, gắn nhà cung cấp, mã máy chủ, giá nhập, giá niêm yết và giới hạn riêng.
- Bổ sung báo cáo doanh thu, giá vốn và lợi nhuận gộp ước tính theo đơn đã được Admin duyệt.
- Đơn mới lưu ảnh chụp giá bán, giá vốn và mã máy chủ tại thời điểm tạo để giữ lịch sử tính toán khi Admin đổi bảng giá. Đơn cũ được bổ sung giá vốn theo cấu hình hiện tại khi chạy migration nên báo cáo lịch sử có thể là ước tính.
- Có migration bổ sung cột cho cơ sở dữ liệu V12 hiện hữu.
- Giữ mục cấu hình API nhà cung cấp đã có; token mã hóa phía máy chủ. Lưu cấu hình không có nghĩa API đã được kiểm thử hoặc tự động gửi đơn.

## Thay đổi trong V12
- Trang `/` mở trang giới thiệu công khai khi khách chưa đăng nhập; thành viên đăng nhập vẫn vào bảng tổng quan cũ.
- Khách có thể xem trước Trang chủ, Dịch vụ, từng nền tảng, Quảng cáo, App/Web và Top Telegram.
- Đăng nhập/Đăng ký nằm ở góc trên bên phải; không đặt các liên kết xác thực trong menu dịch vụ.
- Bỏ hoàn toàn thanh điều hướng dưới cùng.
- Làm mới header, landing page, thẻ dịch vụ, bố cục biểu mẫu và responsive cho màn hình nhỏ; bổ sung thanh thông báo chế độ xem trước.
- Các thao tác gửi yêu cầu từ khách được chặn và yêu cầu đăng nhập. Trang nạp tiền, tài khoản và quản trị vẫn yêu cầu đăng nhập theo quyền.

## Triển khai Render
- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:app`
- Thiết lập `SECRET_KEY` mạnh trong Environment.
- Dùng persistent disk hoặc PostgreSQL để bảo toàn dữ liệu. Sao lưu database trước khi thay phiên bản.
- Đổi mật khẩu admin mặc định ngay sau khi cài đặt nếu tài khoản mặc định đang tồn tại.

## Tình trạng tích hợp
- Duyệt nạp tiền, quản lý số dư, ledger, hoàn tiền và quản lý yêu cầu là các luồng nội bộ trong Flask.
- Cấu hình nhà cung cấp API chưa đồng nghĩa với kết nối hoặc gửi lệnh thật; không có nhà cung cấp nào được xác minh trong bản này.
- Không tự động tạo lượt theo dõi, lượt thích, bình luận, chia sẻ hoặc thành viên giả. Các mục tăng trưởng hướng tới quảng cáo, phân tích và phát triển cộng đồng tự nguyện.
- OTP SMS chưa hoạt động nếu chưa cấu hình nhà cung cấp SMS.

## Kiểm thử
- `app.py` đã qua kiểm tra cú pháp Python (`py_compile`).
- `app.py` đã qua kiểm tra cú pháp Python; schema SQLite và cấu trúc template Jinja đã được kiểm tra tĩnh.
- Chưa chạy được Flask test client trong môi trường đóng gói vì Flask chưa được cài sẵn. Hãy triển khai staging trước khi thay website đang hoạt động và kiểm tra đăng nhập, phân quyền, nạp tiền, đơn hàng, hoàn tiền, dữ liệu bền vững và giao diện trên điện thoại.
