# ON SOCIAL PRO V21 V14 — Catalogue, API, Pricing & Finance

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

## V19 – tự động sao lưu hằng ngày và khôi phục
- Tiến trình web chạy tác vụ sao lưu lúc 00:00 UTC mỗi ngày; có khóa file để tránh nhiều Gunicorn worker tạo trùng bản sao lưu. Nếu ứng dụng bị dừng đúng thời điểm, lần truy cập đầu tiên trong ngày sẽ tạo bản bù.
- Admin → API tích hợp: tạo và tải bản sao lưu ngay; tải file SQLite lên để khôi phục.
- Trước khi thay thế DB, hệ thống kiểm tra SQLite integrity, kiểm tra bảng lõi và tạo bản sao lưu dữ liệu hiện tại.
- Giới hạn upload sao lưu 200 MB. Chỉ nhận file SQLite có cấu trúc ON SOCIAL PRO.
- Bản sao lưu nằm trên BACKUP_DIR; Render cần Persistent Disk. Nên tải bản sao lưu ra ngoài Render định kỳ. Giữ nguyên SECRET_KEY để đọc được token API đã mã hóa.


## V20 — Sao lưu ngoài Render lên Google Drive

### Điểm quan trọng khi dùng Render Free
- V20 bỏ Persistent Disk khỏi `render.yaml` để Blueprint không yêu cầu gói trả phí. Database và bản sao lưu cục bộ nằm trên filesystem tạm của Render Free; có thể mất khi deploy/rebuild hoặc thay instance. Bản sao lưu Google Drive là bản ngoài máy chủ.
- Ở V20, ứng dụng tạo snapshot SQLite mỗi ngày khi nhận request đầu tiên trong ngày. Từ V21, cơ chế này được nâng lên sao lưu mỗi giờ khi tiến trình hoạt động; xem mục V21 bên dưới.
- Bản sao lưu tự động lên Drive chỉ hoạt động sau khi cấu hình đủ hai biến môi trường `GOOGLE_SERVICE_ACCOUNT_JSON` và `GOOGLE_DRIVE_FOLDER_ID`.

### Thiết lập Google Drive (Service Account)
1. Mở Google Cloud Console, tạo project và bật **Google Drive API**.
2. Tạo Service Account, tạo JSON key và sao chép toàn bộ nội dung JSON. Không gửi JSON key vào chat, GitHub hoặc file mã nguồn.
3. Tạo **Shared Drive** trong Google Workspace, tạo thư mục backup bên trong. Service Account không có dung lượng Drive cá nhân riêng; Shared Drive là cách phù hợp cho phương thức xác thực này.
4. Thêm email `client_email` trong JSON làm thành viên Shared Drive với quyền **Content manager** (hoặc quyền đủ tạo/đọc file).
5. Lấy ID thư mục backup từ URL Drive và đặt biến môi trường trong Render → Web Service → Environment:
   - `GOOGLE_SERVICE_ACCOUNT_JSON` = toàn bộ JSON key (dán trong ô Secret).
   - `GOOGLE_DRIVE_FOLDER_ID` = ID thư mục Shared Drive chứa backup.
6. Deploy lại. Vào Admin → Kết nối API → Sao lưu & khôi phục dữ liệu. Trạng thái sẽ hiển thị đã cấu hình; bấm **Sao lưu ngay lên Google Drive** để kiểm tra.
7. Dùng cron-job.org tạo lịch gọi `https://TEN-MIEN-CUA-BAN/health` mỗi 15–30 phút để đánh thức Render Free; V21 sẽ sao lưu giờ hiện tại khi tiến trình hoạt động hoặc khi nhận request đầu tiên sau khi thức dậy.

### Khôi phục
- Trong Admin, danh sách backup Drive hiển thị các file đã lưu. Bấm **Tải file** ở bản cần khôi phục, sau đó chọn file vừa tải trong mục **Khôi phục dữ liệu từ file**.
- Trước khi thay thế database, ứng dụng tạo bản sao lưu dữ liệu hiện tại; nếu Google Drive đã cấu hình, nó cũng cố gắng tải bản dự phòng này lên Drive.
- Giữ nguyên `SECRET_KEY` giữa các lần deploy để phiên đăng nhập và token API mã hóa có thể tiếp tục giải mã.

### Giới hạn và an toàn
- Không có Google account/Drive nào được kết nối tự động từ ChatGPT. Chủ website phải tự tạo Service Account, Shared Drive và khai báo hai biến môi trường trên Render.
- Google Drive API phải được bật; Shared Drive phải cho phép Service Account truy cập. Nếu cấu hình sai, log Render sẽ ghi lý do và bản local vẫn được tạo.
- Tự động backup chạy theo request đầu tiên trong ngày; cron ping bên ngoài là cần thiết nếu website ít truy cập.
- Nên thử tải một file backup và khôi phục trên bản staging trước khi dùng trong môi trường thật. Không xóa các bản backup cũ trước khi xác minh bản mới.


## V21: sao lưu mỗi giờ và đồng bộ Admin

- Khi tiến trình web đang chạy, worker kiểm tra mỗi phút và tạo snapshot SQLite tối đa một lần trong mỗi giờ UTC. Nếu cấu hình Google Drive, snapshot của giờ đó được tải lên Drive; nếu upload lỗi, hệ thống thử lại ở request tiếp theo.
- Trên Render Free, instance có thể ngủ nên worker không thể chạy trong lúc ngủ. Request đầu tiên sau khi thức dậy sẽ tạo snapshot bù cho giờ hiện tại; không thể khôi phục dữ liệu chưa từng được ghi xuống database trong thời gian máy chủ ngừng hoạt động. Nên duy trì dịch vụ ping/cron để đánh thức dịch vụ thường xuyên.
- Khi Admin đang mở trang quản trị, trình duyệt kiểm tra phiên bản database mỗi 15 giây. Nếu có thay đổi, nội dung quản trị tự tải lại nền, giữ tab và vị trí cuộn; không ghi đè khi Admin đang nhập liệu hoặc gửi biểu mẫu. Đây là đồng bộ gần thời gian thực theo chu kỳ 15 giây, không phải WebSocket tức thời.
- Backup Google Drive chỉ hoạt động sau khi cấu hình GOOGLE_SERVICE_ACCOUNT_JSON và GOOGLE_DRIVE_FOLDER_ID, cấp quyền thư mục Shared Drive cho service account và kiểm tra upload thực tế.


## V22 — sao lưu toàn bộ website

- Gói `onsocial-full-site-*.zip` gồm mã nguồn ứng dụng, templates, static assets, `requirements.txt`, `Procfile`, `render.yaml`, README, snapshot SQLite nhất quán và các thư mục upload tìm thấy (`UPLOAD_DIR`/`UPLOAD_FOLDER`, `uploads/`, `instance/uploads/`, `static/uploads/`).
- Tự động tạo gói full-site một lần mỗi ngày UTC khi tiến trình đang chạy; nếu Google Drive đã cấu hình, gói ZIP được tải lên Drive. Nếu upload Drive thất bại, hệ thống giữ gói local và thử lại ở lần kiểm tra tiếp theo. Database riêng vẫn sao lưu mỗi giờ. Trên Render Free, cần cron ping để đánh thức dịch vụ; không thể sao lưu trong lúc instance ngủ.
- Admin → Kết nối API có nút tạo/tải FULL WEBSITE ZIP, tải gói lên Google Drive và tải gói ZIP từ Drive. Có thể tải ZIP lên để kiểm tra và khôi phục database; ứng dụng không tự ghi đè mã nguồn đang chạy qua HTTP. Muốn khôi phục code, giải nén thư mục `source/` và triển khai lại qua GitHub/Render.
- Gói ZIP không chứa `.env`, `.secret_key`, file database đang mở, cache, `__pycache__`, `.git`, virtualenv hoặc thông tin bí mật ở dạng rõ. Nếu muốn mang theo `SECRET_KEY` và thông tin Google Drive, đặt `BACKUP_ENCRYPTION_KEY` thành một Fernet key hợp lệ trong Render; khi đó các giá trị bí mật được lưu trong `secure/secrets.json.fernet`. Giữ riêng `BACKUP_ENCRYPTION_KEY` an toàn ở nơi khác; không đưa key này vào ZIP hoặc GitHub. Có thể tạo key bằng `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
- Nếu không cấu hình `BACKUP_ENCRYPTION_KEY`, secrets bị loại khỏi gói. Sau khi khôi phục, phải cấu hình lại `SECRET_KEY`, `GOOGLE_SERVICE_ACCOUNT_JSON`, `GOOGLE_DRIVE_FOLDER_ID` và `BACKUP_ENCRYPTION_KEY` từ kho bí mật. Không gửi các giá trị này trong chat.
- Full-site archive tự động chỉ lưu local nếu chưa cấu hình Drive; trên filesystem tạm Render Free, bản local có thể mất khi deploy/restart. Cần cấu hình Google Drive và kiểm tra tải ZIP thành công để có bản ngoài máy chủ.
- Kiểm tra manifest và SQLite integrity trước khi chấp nhận ZIP. Tác vụ khôi phục trong Admin chỉ thay database; mã nguồn và upload cần khôi phục/triển khai riêng từ ZIP.
