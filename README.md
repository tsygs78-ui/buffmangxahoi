# ON SOCIAL PRO V10 – Quy trình quản trị mới

## Các phần được bổ sung
- Danh mục dịch vụ có giá bán, giá vốn, số lượng tối thiểu/tối đa và mã dịch vụ đối tác; Admin có thể thêm, sửa, ẩn/hiện.
- Luồng đơn dịch vụ: thành viên chọn nền tảng, chọn dịch vụ, nhập liên kết và số lượng; hệ thống kiểm tra giới hạn và số dư, giữ tiền; Admin duyệt hoặc từ chối và hoàn tiền.
- Top từ khóa Telegram: thành viên gửi từ khóa + liên kết; Admin báo giá; thành viên tự xác nhận; chỉ lúc xác nhận mới trừ số dư; Admin cập nhật tiến độ hoặc từ chối và hoàn tiền.
- Nhà cung cấp: lưu cấu hình HTTPS, token mã hóa, chỉnh sửa cấu hình, mã dịch vụ trên từng dịch vụ.
- Sổ công nợ nhà cung cấp nội bộ: ghi mã đối soát, số tiền, hạn thanh toán và đánh dấu đã thanh toán. Sổ này không chứng minh nhà cung cấp đã đồng ý điều khoản trả cuối tháng.
- Nạp tiền giữ quy tắc 100.000đ–10.000.000đ, QR hết hạn sau 10 phút, Admin xác nhận tiền vào tài khoản mới cộng số dư.
- Giữ các trang thành viên, quảng cáo, App/Web, đăng nhập và điều hướng 5 mục.

## Giới hạn tích hợp
- Không kết nối HQLikes để phân phối lượt theo dõi, tim, bình luận, chia sẻ hoặc thành viên nhân tạo.
- API provider hiện là cấu hình lưu trữ được mã hóa; chưa có adapter API chính thức nào được xác minh, chưa gửi lệnh ra nhà cung cấp. Không bật provider chưa xác minh.
- Không thể kiểm tra kết nối thực tế khi chưa có tài liệu API của đối tác hợp lệ, endpoint kiểm tra, quyền truy cập và thông tin xác thực. Không nhập secret vào mã nguồn hoặc gửi qua chat; dùng biến môi trường/secret manager của hosting.
- SMS OTP quên mật khẩu chưa gửi được nếu chưa cấu hình nhà cung cấp SMS.

## Cài đặt / chạy
```bash
pip install -r requirements.txt
python app.py
```

Render:
- Build: `pip install -r requirements.txt`
- Start: `gunicorn app:app`
- Thiết lập `SECRET_KEY` trong Environment.
- Cần SQLite persistent disk hoặc PostgreSQL để tránh mất dữ liệu khi redeploy/restart. Sao lưu database trước khi nâng cấp.
- Đổi mật khẩu admin mặc định ngay sau khi đăng nhập lần đầu: `admin` / `ChangeMe123!`.

## Kiểm thử trong môi trường build
- `python -m py_compile app.py` đã chạy thành công.
- Cấu trúc bảng SQLite mới đã được kiểm tra bằng sqlite3.
- Chưa chạy được kiểm thử Flask end-to-end trong môi trường tạo ZIP do Flask chưa được cài và môi trường không có kết nối tải gói. Hãy cài `requirements.txt` và kiểm thử đăng nhập, tạo đơn, duyệt/hoàn đơn, báo giá Telegram, xác nhận báo giá và nạp QR trên staging trước khi cập nhật website đang chạy.
