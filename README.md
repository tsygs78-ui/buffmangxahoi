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
