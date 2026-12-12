# ON SOCIAL PRO V8

Website Flask + SQLite cho quản lý yêu cầu phát triển mạng xã hội thật, chiến dịch quảng cáo, yêu cầu App/Web, thành viên, số dư và nạp tiền QR.

## Chạy local
```bash
pip install -r requirements.txt
python app.py
```
Mở http://127.0.0.1:5000

## Deploy Render
- Build: `pip install -r requirements.txt`
- Start: `gunicorn app:app`
- Environment: đặt `SECRET_KEY` dài, ngẫu nhiên; cấu hình Persistent Disk để lưu SQLite tại thư mục ứng dụng hoặc chuyển `DB` sang mount path.
- Không dùng tài khoản admin mặc định lâu dài. Đổi mật khẩu ngay sau lần đăng nhập đầu tiên.

## Chức năng V8
- Đăng nhập / đăng ký, Trang chủ, 5 tab điều hướng đáy trên điện thoại.
- BUFF: danh mục tăng trưởng thật theo Facebook, Instagram, TikTok, Telegram; không tự động tạo follow/like/comment giả.
- Quảng cáo: gửi yêu cầu chiến dịch, nền tảng, mục tiêu, URL, đối tượng và ngân sách dự kiến. Admin phản hồi trạng thái. Không tự trừ tiền và không tự chạy quảng cáo khi chưa có xác nhận và quyền truy cập.
- App/Web: gửi yêu cầu thiết kế/phát triển và nhận báo giá.
- Tài khoản: số dư, lịch sử nạp và biến động số dư.
- Nạp tiền: 100.000–10.000.000 VND, QR VietQR theo mã chuyển khoản, yêu cầu hết hạn sau 10 phút; Admin đối soát thủ công.
- Admin: duyệt nạp, thành viên, danh mục, yêu cầu chiến dịch và App/Web, cấu hình API.

## Tích hợp quảng cáo
Supermetrics đã được kết nối trong ChatGPT, nhưng tài khoản Meta/Instagram/TikTok/Google Ads phải được người dùng cấp quyền riêng. Bản website này chưa tích hợp trực tiếp Supermetrics API; không lưu token Supermetrics trong trình duyệt. Cần triển khai backend OAuth/API theo tài liệu và quyền hợp lệ trước khi bật thao tác quảng cáo thực tế.

## Lưu ý bảo mật
- Đặt SECRET_KEY riêng trong môi trường production.
- Dùng HTTPS, sao lưu cơ sở dữ liệu và bật persistent storage.
- Cấu hình OTP qua nhà cung cấp SMS trước khi bật chức năng đặt lại mật khẩu bằng điện thoại.
- QR hết hạn là hết hạn yêu cầu trong hệ thống, không đảm bảo ngân hàng tự từ chối giao dịch; Admin phải đối soát nếu khách đã chuyển tiền.


## V9 – cập nhật API và giao diện
- Giao diện nội bộ nền trắng, đăng nhập/đăng ký giữ nền tối; 5 menu cố định phía dưới trên điện thoại.
- Mức nạp tiền: tối thiểu 100.000đ, tối đa 10.000.000đ; QR yêu cầu hết hạn sau 10 phút và Admin phải đối soát thực nhận.
- Trung tâm API lưu token đã mã hóa, nhưng chưa tự nhận là kết nối thật khi chưa có kiểm thử. Hệ thống chặn lưu cấu hình HQLikes do API này dùng để phân phối tương tác nhân tạo.
- Không có API buff giả nào được tích hợp; đơn dịch vụ hiện là yêu cầu nội bộ chờ Admin xử lý. Các tích hợp API tiếp theo chỉ dành cho API chính thức/được ủy quyền như quảng cáo, quản lý nội dung và thống kê.
- Quên mật khẩu OTP qua SMS chưa gửi được cho đến khi cấu hình nhà cung cấp SMS.
