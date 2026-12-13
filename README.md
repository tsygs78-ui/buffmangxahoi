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


## V16 — API integration settings & data persistence
- API platform selector supports Đa nền tảng, Facebook, Instagram, TikTok and Telegram.
- API types: official platform API, authorized partner REST API, OAuth 2.0, webhook and licensed custom API.
- Provider tokens remain encrypted server-side; token values are never rendered back into the page.
- Database path can be configured with `DATABASE_PATH` (or `DB_PATH`). Use a persistent mounted disk for this path in production. Set `SECRET_KEY` to a stable secret (or `SECRET_KEY_FILE` to a file on the same persistent disk) so encrypted API tokens remain decryptable after redeploy. Set `BACKUP_DIR` to a persistent backup location as well.
- SQLite uses WAL and FULL synchronous mode for stronger durability. Existing database is snapshotted before app startup migrations.
- Admin can download a complete SQLite backup from Admin → Kết nối API → Sao lưu dữ liệu hệ thống. Keep copies off-server too.
- Refreshing the page or logging out does not erase server-side database records. Deploying to ephemeral storage can still erase them; persistent disk is required.

## V17 — workspace UI & AJAX form actions
- Admin workspace refreshed with lighter, cleaner card surfaces, improved hierarchy, responsive API provider cards and clearer form grouping.
- Admin POST forms now submit asynchronously: after the server confirms the save, the dashboard data is refreshed in place without a full page navigation. The current admin section, URL hash and scroll position are retained; a toast reports success or failure.
- Database persistence remains server-side. This UI behavior does not replace persistent disk configuration, stable SECRET_KEY, or regular off-server backups.
- Database backup download remains a normal file download and is not intercepted by the asynchronous form handler.

## V18 — API scope, Render health check & backup hardening
- API scope `all` is a shared configuration label for Facebook, Instagram, TikTok and Telegram. It does not bypass provider compatibility, platform permissions or OAuth scopes; use separate provider records when credentials differ.
- Added `/health` for Render health checks and a `render.yaml` Blueprint example with a Persistent Disk mounted at `/var/data`, database at `/var/data/onsocial.db`, and backups at `/var/data/backups`.
- Existing databases are snapshotted before startup migrations using SQLite's online backup API. Manual Admin backup creates a timestamped SQLite snapshot; local retention is limited to the latest 30 snapshots.
- Important: Render Persistent Disk is required for data to survive restarts/deploys and may incur a plan charge. Local snapshots on the same disk are not off-site disaster recovery. Download copies regularly and store them outside Render. If the app is down, retrieve the existing backup from the mounted disk using Render Shell or restore it through an operator procedure.
- Keep the original `SECRET_KEY` when restoring a database containing encrypted API credentials. Changing it makes existing encrypted tokens unreadable.
- This version does not automatically upload backups to an external cloud bucket and does not provide a one-click database restore page. `/health` only reports app/database reachability; it does not repair an outage.
