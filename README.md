# ON SOCIAL PRO — bản ZIP giao diện và quản lý đơn

## Chạy local
Yêu cầu Python 3.10+.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```
Mở http://127.0.0.1:5000

## Tài khoản quản trị khởi tạo
- Tên đăng nhập: `admin`
- Mật khẩu: `ChangeMe123!`

Đổi mật khẩu quản trị ngay sau lần đăng nhập đầu tiên. Đặt biến môi trường `SECRET_KEY` riêng trước khi triển khai. Bản demo này chưa có màn hình đổi mật khẩu.

## Đã có trong bản này
- Giao diện responsive tông đen, xanh neon.
- Đăng ký/đăng nhập, mật khẩu được băm.
- 4 khu vực Facebook, Instagram, TikTok, Telegram.
- Danh mục dịch vụ và bảng giá tách theo nền tảng.
- Thành viên gửi yêu cầu dịch vụ, nhập URL và số lượng.
- Kiểm tra số dư và giới hạn số lượng.
- Tiền được giữ/trừ khi tạo đơn; Admin từ chối sẽ hoàn lại.
- Đơn ở trạng thái chờ duyệt; Admin duyệt/từ chối.
- Yêu cầu nâng cấp/quản lý tài khoản mạng xã hội theo từng nền tảng.
- Admin duyệt/từ chối yêu cầu nâng cấp.
- Admin thêm dịch vụ, bật/tắt dịch vụ, cộng/trừ số dư.
- Nhật ký số dư cơ bản.

## Chưa có — cần tích hợp riêng
- Chưa kết nối API nhà cung cấp thực tế.
- Nút duyệt hiện chỉ ghi nhận `approved`, KHÔNG tự chạy dịch vụ.
- Chưa có cổng nạp/rút thanh toán.
- Chưa có đồng bộ phân tích trực tiếp từ API chính thức.
- Chưa có chức năng sửa/xóa giá dịch vụ, quản lý gói nâng cấp định nghĩa sẵn, phân quyền nhiều cấp, CSRF nâng cao, rate-limit và quy trình production.
- Dịch vụ mẫu chỉ là mục minh họa quản lý/phân tích/chiến dịch hợp lệ; không tự tạo tim, follow, bình luận, view giả.

Chỉ tích hợp API và tính năng được nền tảng cho phép, có sự ủy quyền hợp lệ. Không yêu cầu người dùng cung cấp mật khẩu mạng xã hội.


## Trung tâm tích hợp API (bản chuẩn bị)

- Admin có thể lưu nhiều cấu hình API, phân theo Facebook, Instagram, TikTok và Telegram.
- API token được mã hóa bằng Fernet trước khi lưu SQLite; giao diện không hiển thị lại token.
- Chỉ chấp nhận Base URL HTTPS. Cấu hình mới ở trạng thái **Chưa xác minh** và không thể bật chạy.
- Chưa có tài liệu API nhà cung cấp nên phiên bản này **chưa gửi đơn, chưa đồng bộ dịch vụ và chưa truy vấn trạng thái**. Không có API chuẩn chung cho mọi nhà cung cấp; cần tài liệu endpoint, kiểu xác thực, request/response và mã dịch vụ cụ thể để viết adapter đúng.
- Chỉ tích hợp API chính thức hoặc dịch vụ được nền tảng cho phép; không tích hợp tăng tương tác giả, spam hoặc thao túng chỉ số.

### Bảo mật triển khai

- Đặt biến môi trường `SECRET_KEY` cố định, ngẫu nhiên và đủ mạnh trước khi triển khai.
- Dùng HTTPS, bảo vệ file SQLite và file `.secret_key`; không đưa chúng lên kho mã công khai.
- Sao lưu DB và khóa bí mật cùng nhau. Nếu đổi `SECRET_KEY`, token đã mã hóa có thể không giải mã được.
- Thay mật khẩu Admin mặc định `admin` / `ChangeMe123!` ngay sau lần đăng nhập đầu tiên.

## Cập nhật nạp tiền QR
- Thành viên tạo yêu cầu nạp tối thiểu 20.000 VNĐ.
- Hệ thống tạo mã chuyển khoản riêng và QR VietQR theo đúng số tiền.
- Tiền chỉ được cộng sau khi Admin xác nhận giao dịch thực tế và duyệt; thao tác duyệt được khóa theo trạng thái để tránh cộng trùng.
- Admin cấu hình ngân hàng tại mục Quản trị → Quản trị nạp tiền QR; lịch sử lưu người duyệt và thời gian.
- Cần cấu hình `SECRET_KEY` ổn định trên Render và dùng database lưu trữ bền vững. Sao lưu database định kỳ.

## Tích hợp nhà cung cấp
Trung tâm API hiện tại chỉ lưu cấu hình/token được mã hóa. Không có nhà cung cấp nào được kết nối hoặc xác minh trong ZIP này. Không tự nhập token giả hoặc bật provider khi chưa kiểm thử. Chỉ triển khai API quản lý nội dung, quảng cáo và thống kê chính thức/được nền tảng cho phép; không tích hợp dịch vụ tương tác giả.
