import os, sqlite3, secrets, hashlib
from datetime import datetime, timedelta
from urllib.parse import quote
from functools import wraps
from flask import Flask, g, render_template, request, redirect, url_for, session, flash, send_file
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import tempfile, threading, time, zipfile, json, hashlib, pathlib
from cryptography.fernet import Fernet, InvalidToken
from drive_backup import upload_backup, list_backups, download_backup, drive_is_configured, drive_service_email, DriveBackupError

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.environ.get("DATABASE_PATH") or os.environ.get("DB_PATH") or os.path.join(BASE, "onsocial.db")
DB = os.path.abspath(DB)
os.makedirs(os.path.dirname(DB), exist_ok=True)
BACKUP_DIR = os.environ.get("BACKUP_DIR", os.path.join(BASE, "backups"))
os.makedirs(BACKUP_DIR, exist_ok=True)
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024
# Keep a stable key between restarts on a persistent deployment. In production, set SECRET_KEY.
_key_file = os.path.abspath(os.environ.get("SECRET_KEY_FILE", os.path.join(BASE, ".secret_key")))
os.makedirs(os.path.dirname(_key_file), exist_ok=True)
if os.environ.get("SECRET_KEY"):
    app.secret_key = os.environ["SECRET_KEY"]
else:
    if not os.path.exists(_key_file):
        with open(_key_file, "w", encoding="utf-8") as _f: _f.write(secrets.token_urlsafe(48))
    with open(_key_file, encoding="utf-8") as _f: app.secret_key = _f.read().strip()
_fernet = Fernet(__import__("base64").urlsafe_b64encode(hashlib.sha256(app.secret_key.encode()).digest()))

def encrypt_secret(value):
    return _fernet.encrypt(value.encode()).decode() if value else ""

def decrypt_secret(value):
    if not value: return ""
    try: return _fernet.decrypt(value.encode()).decode()
    except InvalidToken: return ""

PLATFORMS = {
 "facebook": ("Facebook", "f", "fb"),
 "instagram": ("Instagram", "◎", "ig"),
 "tiktok": ("TikTok", "♪", "tt"),
 "telegram": ("Telegram", "➤", "tg"),
}

def conn():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.execute("PRAGMA journal_mode=WAL")
        g.db.execute("PRAGMA synchronous=FULL")
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db

@app.teardown_appcontext
def close_db(_):
    c = g.pop("db", None)
    if c: c.close()

def create_database_backup(prefix="onsocial-backup"):
    """Create a consistent SQLite snapshot using SQLite's online backup API."""
    if not os.path.exists(DB) or os.path.getsize(DB) == 0:
        raise FileNotFoundError("Database chưa tồn tại")
    os.makedirs(BACKUP_DIR, exist_ok=True)
    stamp = datetime.utcnow().strftime("%Y%m%d-%H%M%S-%f")
    target = os.path.join(BACKUP_DIR, f"{prefix}-{stamp}.sqlite3")
    src = sqlite3.connect(DB, timeout=30)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    # Keep the latest 30 local snapshots to avoid filling the persistent disk.
    backups = sorted((os.path.join(BACKUP_DIR, f) for f in os.listdir(BACKUP_DIR)
                      if f.endswith(".sqlite3") and f.startswith("onsocial-")),
                     key=os.path.getmtime, reverse=True)
    for stale in backups[30:]:
        try: os.remove(stale)
        except OSError: pass
    return target


def create_full_site_backup():
    """Create a verifiable full-site package: source, templates, assets, DB snapshot and available uploads.
    Secret environment values are included only as a Fernet-encrypted bundle when BACKUP_ENCRYPTION_KEY is set.
    """
    os.makedirs(BACKUP_DIR, exist_ok=True)
    stamp = datetime.utcnow().strftime("%Y%m%d-%H%M%S-%f")
    target = os.path.join(BACKUP_DIR, f"onsocial-full-site-{stamp}.zip")
    db_snapshot = create_database_backup("onsocial-full-site-db")
    included = []
    excluded_dirs = {".git", ".venv", "venv", "__pycache__", "node_modules", "backups", ".pytest_cache"}
    excluded_names = {".env", ".secret_key", "onsocial.db", "onsocial.db-wal", "onsocial.db-shm"}
    root_files = {"app.py", "drive_backup.py", "site_backup.py", "requirements.txt", "Procfile", "render.yaml", "README.md", "runtime.txt"}
    upload_roots = []
    configured_upload = os.environ.get("UPLOAD_DIR") or os.environ.get("UPLOAD_FOLDER")
    if configured_upload:
        upload_roots.append(os.path.abspath(configured_upload))
    upload_roots.extend([os.path.join(BASE, "uploads"), os.path.join(BASE, "instance", "uploads"), os.path.join(BASE, "static", "uploads")])
    upload_roots = list(dict.fromkeys(x for x in upload_roots if os.path.isdir(x)))
    hashes = {}
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        # Include the app's source and deployment descriptors, not runtime caches or secrets.
        for name in sorted(os.listdir(BASE)):
            full = os.path.join(BASE, name)
            if os.path.isfile(full) and name in root_files:
                archive.write(full, "source/" + name)
                included.append("source/" + name)
            elif os.path.isdir(full) and name in {"templates", "static"}:
                for current, dirs, files in os.walk(full):
                    dirs[:] = [d for d in dirs if d not in excluded_dirs]
                    for filename in files:
                        if filename in excluded_names or filename.endswith((".pyc", ".sqlite3", ".db")):
                            continue
                        src = os.path.join(current, filename)
                        rel = os.path.relpath(src, BASE).replace(os.sep, "/")
                        arc = "source/" + rel
                        archive.write(src, arc); included.append(arc)
        # Preserve user-uploaded assets if an upload directory is configured or present.
        for upload_root in upload_roots:
            for current, dirs, files in os.walk(upload_root):
                dirs[:] = [d for d in dirs if d not in excluded_dirs]
                for filename in files:
                    src = os.path.join(current, filename)
                    rel = os.path.relpath(src, upload_root).replace(os.sep, "/")
                    arc = "uploads/" + os.path.basename(upload_root) + "/" + rel
                    archive.write(src, arc); included.append(arc)
        archive.write(db_snapshot, "data/database.sqlite3")
        included.append("data/database.sqlite3")
        # Preserve encryption compatibility without ever putting credentials in clear text.
        secret_names = ["SECRET_KEY", "GOOGLE_SERVICE_ACCOUNT_JSON", "GOOGLE_DRIVE_FOLDER_ID"]
        secret_values = {k: os.environ[k] for k in secret_names if os.environ.get(k)}
        if not secret_values and not os.environ.get("SECRET_KEY") and os.path.exists(_key_file):
            try:
                secret_values["SECRET_KEY"] = open(_key_file, encoding="utf-8").read().strip()
            except OSError:
                pass
        encryption_key = os.environ.get("BACKUP_ENCRYPTION_KEY", "").strip()
        secrets_status = "excluded_no_encryption_key"
        if secret_values and encryption_key:
            try:
                secret_cipher = Fernet(encryption_key.encode())
                encrypted = secret_cipher.encrypt(json.dumps(secret_values).encode())
                archive.writestr("secure/secrets.json.fernet", encrypted)
                included.append("secure/secrets.json.fernet")
                secrets_status = "encrypted"
            except Exception as exc:
                app.logger.warning("Không thể mã hóa gói bí mật trong full backup: %s", exc)
                secrets_status = "encryption_failed_excluded"
        hashes = {name: hashlib.sha256(archive.read(name)).hexdigest() for name in included}
        manifest = {
            "product": "ON SOCIAL PRO", "format_version": 1,
            "created_at_utc": datetime.utcnow().isoformat() + "Z",
            "database_included": True, "source_included": True,
            "uploads_included": bool(upload_roots), "upload_directories": [os.path.basename(x) for x in upload_roots],
            "encrypted_secrets": secrets_status,
            "restore_note": "Restore source by redeploying source/ files; restore database via Admin full-site restore or manual SQLite restore.",
            "files": sorted(included), "sha256": hashes
        }
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    try:
        os.remove(db_snapshot)
    except OSError:
        pass
    # Keep the latest 7 full-site packages locally; off-site copies remain in Drive.
    old = sorted((os.path.join(BACKUP_DIR, f) for f in os.listdir(BACKUP_DIR)
                  if f.startswith("onsocial-full-site-") and f.endswith(".zip")), key=os.path.getmtime, reverse=True)
    for stale in old[7:]:
        try: os.remove(stale)
        except OSError: pass
    return target


def validate_full_site_archive(path):
    with zipfile.ZipFile(path, "r") as archive:
        entries = archive.infolist()
        names = {item.filename for item in entries}
        if len(entries) > 10000 or sum(item.file_size for item in entries) > 500 * 1024 * 1024:
            raise ValueError("Gói sao lưu vượt giới hạn kích thước an toàn.")
        if "manifest.json" not in names or "data/database.sqlite3" not in names:
            raise ValueError("Gói sao lưu thiếu manifest hoặc database.")
        manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
        if manifest.get("product") != "ON SOCIAL PRO" or not manifest.get("source_included"):
            raise ValueError("Gói không phải bản sao lưu đầy đủ ON SOCIAL PRO hợp lệ.")
        checksums = manifest.get("sha256") or {}
        for member, expected in checksums.items():
            if member not in names or hashlib.sha256(archive.read(member)).hexdigest() != expected:
                raise ValueError("Gói sao lưu không khớp checksum: " + str(member))
        db_bytes = archive.read("data/database.sqlite3")
    fd, candidate = tempfile.mkstemp(prefix="onsocial-full-restore-", suffix=".sqlite3", dir=os.path.dirname(DB))
    with os.fdopen(fd, "wb") as out:
        out.write(db_bytes)
    check = sqlite3.connect(candidate)
    try:
        result = check.execute("PRAGMA integrity_check").fetchone()
        tables = {r[0] for r in check.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not result or result[0] != "ok" or not {"users", "services"}.issubset(tables):
            raise ValueError("Database trong gói sao lưu bị lỗi hoặc không đúng cấu trúc.")
    except Exception:
        try: os.remove(candidate)
        except OSError: pass
        raise
    finally:
        check.close()
    return candidate


_backup_lock = threading.Lock()

def run_hourly_backup_if_due():
    """Create one local and one Drive snapshot per UTC hour across workers."""
    hour = datetime.utcnow().strftime("%Y-%m-%d-%H")
    os.makedirs(BACKUP_DIR, exist_ok=True)
    local_marker = os.path.join(BACKUP_DIR, ".hourly-local-" + hour)
    cloud_marker = os.path.join(BACKUP_DIR, ".hourly-drive-" + hour)
    lock_path = local_marker + ".lock"
    with _backup_lock:
        try:
            lock_fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            # Recover a stale lock left by a process that was terminated mid-backup.
            try:
                if time.time() - os.path.getmtime(lock_path) > 600:
                    os.remove(lock_path)
                    lock_fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                else:
                    return
            except (OSError, FileExistsError):
                return
        os.close(lock_fd)
        try:
            target = None
            try:
                if not os.path.exists(local_marker):
                    target = create_database_backup("onsocial-hourly")
                    temp_marker = local_marker + ".tmp"
                    with open(temp_marker, "w", encoding="utf-8") as marker_file:
                        marker_file.write(target)
                    os.replace(temp_marker, local_marker)
                else:
                    with open(local_marker, encoding="utf-8") as marker_file:
                        saved = marker_file.read().strip()
                    if saved and os.path.exists(saved):
                        target = saved
            except Exception:
                app.logger.exception("Sao lưu cục bộ theo giờ thất bại")
                return
            if not drive_is_configured() or os.path.exists(cloud_marker) or not target:
                return
            try:
                uploaded = upload_backup(target)
                temp_marker = cloud_marker + ".tmp"
                with open(temp_marker, "w", encoding="utf-8") as marker_file:
                    marker_file.write(uploaded.get("id", "uploaded"))
                os.replace(temp_marker, cloud_marker)
                app.logger.info("Đã sao lưu Google Drive theo giờ: %s", uploaded.get("name", os.path.basename(target)))
            except Exception:
                app.logger.exception("Sao lưu Google Drive theo giờ thất bại; sẽ thử lại ở request sau")
        finally:
            try: os.remove(lock_path)
            except OSError: pass


@app.before_request
def hourly_backup_hook():
    # On Render Free this also catches up on the first request after the instance wakes.
    if os.path.exists(DB) and os.path.getsize(DB) > 0:
        run_hourly_backup_if_due()
        run_daily_full_site_backup_if_due()

_daily_site_lock = threading.Lock()
def run_daily_full_site_backup_if_due():
    """One full-site archive per UTC day; retry Drive upload until successful."""
    day = datetime.utcnow().strftime("%Y-%m-%d")
    marker = os.path.join(BACKUP_DIR, ".daily-full-site-" + day)
    lock = os.path.join(BACKUP_DIR, ".daily-full-site.lock")
    with _daily_site_lock:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            try:
                if time.time() - os.path.getmtime(lock) > 900:
                    os.remove(lock)
                    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                else:
                    return
            except OSError:
                return
        os.close(fd)
        try:
            package = None
            if os.path.exists(marker):
                try:
                    with open(marker, encoding="utf-8") as f:
                        saved = f.read().strip()
                    if saved and os.path.exists(saved):
                        package = saved
                except OSError:
                    package = None
            if not package:
                package = create_full_site_backup()
                temp = marker + ".tmp"
                with open(temp, "w", encoding="utf-8") as f:
                    f.write(package)
                os.replace(temp, marker)
            cloud_marker = marker + ".drive"
            if drive_is_configured() and not os.path.exists(cloud_marker):
                uploaded = upload_backup(package)
                with open(cloud_marker + ".tmp", "w", encoding="utf-8") as f:
                    f.write(uploaded.get("id", "uploaded"))
                os.replace(cloud_marker + ".tmp", cloud_marker)
                app.logger.info("Đã tải full-site backup lên Drive: %s", uploaded.get("name", os.path.basename(package)))
        except Exception:
            app.logger.exception("Sao lưu toàn bộ website thất bại; hệ thống sẽ thử lại")
        finally:
            try: os.remove(lock)
            except OSError: pass


def init_db():
    # Snapshot an existing database before schema/catalog migrations.
    if os.path.exists(DB) and os.path.getsize(DB) > 0:
        try:
            create_database_backup("onsocial-before-startup")
        except Exception as exc:
            app.logger.exception("Không thể tạo bản sao lưu trước khi migrate: %s", exc)
    c = sqlite3.connect(DB)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(
      id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
      role TEXT NOT NULL DEFAULT 'member', balance INTEGER NOT NULL DEFAULT 0,
      created_at TEXT NOT NULL, phone TEXT NOT NULL DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS services(
      id INTEGER PRIMARY KEY, platform TEXT NOT NULL, name TEXT NOT NULL,
      description TEXT DEFAULT '', price INTEGER NOT NULL DEFAULT 0,
      min_qty INTEGER NOT NULL DEFAULT 1, max_qty INTEGER NOT NULL DEFAULT 10000,
      active INTEGER NOT NULL DEFAULT 1, source TEXT NOT NULL DEFAULT 'manual',
      cost_price INTEGER NOT NULL DEFAULT 0, provider_service_code TEXT NOT NULL DEFAULT '',
      category TEXT NOT NULL DEFAULT 'general'
    );
    CREATE TABLE IF NOT EXISTS orders(
      id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
      service_id INTEGER NOT NULL REFERENCES services(id), target TEXT NOT NULL,
      quantity INTEGER NOT NULL, total INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
      note TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
      unit_price_snapshot INTEGER NOT NULL DEFAULT 0, unit_cost_snapshot INTEGER NOT NULL DEFAULT 0,
      server_code_snapshot TEXT NOT NULL DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS upgrade_requests(
      id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
      platform TEXT NOT NULL, account_label TEXT NOT NULL, package_name TEXT NOT NULL,
      duration_days INTEGER NOT NULL, total INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
      created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS api_providers(
      id INTEGER PRIMARY KEY, name TEXT NOT NULL, platform TEXT NOT NULL,
      base_url TEXT NOT NULL, api_style TEXT NOT NULL DEFAULT 'custom',
      api_token_enc TEXT NOT NULL DEFAULT '', notes TEXT DEFAULT '',
      enabled INTEGER NOT NULL DEFAULT 0, connection_state TEXT NOT NULL DEFAULT 'not_configured',
      created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS service_servers(
      id INTEGER PRIMARY KEY, service_id INTEGER NOT NULL REFERENCES services(id),
      provider_id INTEGER REFERENCES api_providers(id), server_code TEXT NOT NULL,
      title TEXT NOT NULL, description TEXT DEFAULT '', cost_price INTEGER NOT NULL DEFAULT 0,
      sale_price INTEGER NOT NULL DEFAULT 0, min_qty INTEGER NOT NULL DEFAULT 1,
      max_qty INTEGER NOT NULL DEFAULT 10000, active INTEGER NOT NULL DEFAULT 1,
      created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS app_settings(key TEXT PRIMARY KEY, value TEXT NOT NULL DEFAULT '');
    CREATE TABLE IF NOT EXISTS deposits(
      id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
      amount INTEGER NOT NULL, transfer_code TEXT UNIQUE NOT NULL,
      status TEXT NOT NULL DEFAULT 'pending', admin_id INTEGER REFERENCES users(id),
      admin_note TEXT DEFAULT '', created_at TEXT NOT NULL, reviewed_at TEXT,
      expires_at TEXT
    );
    CREATE TABLE IF NOT EXISTS promotion_requests(
      id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
      platform TEXT NOT NULL, objective TEXT NOT NULL, target_url TEXT NOT NULL,
      audience TEXT NOT NULL DEFAULT '', budget INTEGER NOT NULL, note TEXT DEFAULT '',
      status TEXT NOT NULL DEFAULT 'pending', admin_note TEXT DEFAULT '',
      created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS app_requests(
      id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
      request_type TEXT NOT NULL, description TEXT NOT NULL, budget INTEGER NOT NULL DEFAULT 0,
      status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS ledger(
      id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
      amount INTEGER NOT NULL, kind TEXT NOT NULL, memo TEXT NOT NULL, created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS telegram_keyword_requests(
      id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
      keyword TEXT NOT NULL, target_url TEXT NOT NULL, description TEXT DEFAULT '',
      quoted_price INTEGER NOT NULL DEFAULT 0, admin_note TEXT DEFAULT '',
      status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL,
      quoted_at TEXT, accepted_at TEXT
    );
    CREATE TABLE IF NOT EXISTS supplier_payables(
      id INTEGER PRIMARY KEY, provider_id INTEGER REFERENCES api_providers(id),
      reference TEXT NOT NULL, amount INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'unpaid',
      due_date TEXT DEFAULT '', paid_at TEXT DEFAULT '', note TEXT DEFAULT '', created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS refund_requests(
      id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
      order_id INTEGER NOT NULL UNIQUE REFERENCES orders(id), amount INTEGER NOT NULL,
      reason TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', admin_note TEXT DEFAULT '',
      created_at TEXT NOT NULL, reviewed_at TEXT
    );
    """)
    service_columns = {row[1] for row in c.execute("PRAGMA table_info(services)").fetchall()}
    for col, definition in [("cost_price", "INTEGER NOT NULL DEFAULT 0"), ("provider_service_code", "TEXT NOT NULL DEFAULT ''"), ("category", "TEXT NOT NULL DEFAULT 'general'")]:
        if col not in service_columns: c.execute(f"ALTER TABLE services ADD COLUMN {col} {definition}")
    order_columns = {row[1] for row in c.execute("PRAGMA table_info(orders)").fetchall()}
    for col, definition in [("unit_price_snapshot", "INTEGER NOT NULL DEFAULT 0"), ("unit_cost_snapshot", "INTEGER NOT NULL DEFAULT 0"), ("server_code_snapshot", "TEXT NOT NULL DEFAULT ''")]:
        if col not in order_columns: c.execute(f"ALTER TABLE orders ADD COLUMN {col} {definition}")
    c.execute("UPDATE orders SET unit_price_snapshot=CAST(total / CASE WHEN quantity>0 THEN quantity ELSE 1 END AS INTEGER) WHERE unit_price_snapshot=0 AND total>0")
    c.execute("UPDATE orders SET unit_cost_snapshot=COALESCE((SELECT cost_price FROM services WHERE services.id=orders.service_id),0) WHERE unit_cost_snapshot=0")
    user_columns = {row[1] for row in c.execute("PRAGMA table_info(users)").fetchall()}
    if "phone" not in user_columns:
        c.execute("ALTER TABLE users ADD COLUMN phone TEXT NOT NULL DEFAULT ''")
    # Safe migration for databases created before QR expiry was introduced.
    deposit_columns = {row[1] for row in c.execute("PRAGMA table_info(deposits)").fetchall()}
    if "expires_at" not in deposit_columns:
        c.execute("ALTER TABLE deposits ADD COLUMN expires_at TEXT")
        c.execute("UPDATE deposits SET expires_at=datetime(created_at, '+10 minutes') WHERE expires_at IS NULL")
    if not c.execute("SELECT id FROM users WHERE username='admin'").fetchone():
        c.execute("INSERT INTO users(username,password_hash,role,balance,created_at) VALUES(?,?,?,?,?)",
          ("admin", generate_password_hash("ChangeMe123!"), "admin", 0, datetime.utcnow().isoformat()))
    # V15 catalogue: replace customer-visible V14 entries with detailed, legitimate services.
    catalog_version = c.execute("SELECT value FROM app_settings WHERE key='service_catalog_version'").fetchone()
    if not catalog_version or catalog_version[0] != '15':
        c.execute("UPDATE services SET active=0")
        examples = [
          # Facebook — services corresponding to requested categories, delivered through
          # official ads, content operations, moderation and real audience analytics.
          ("facebook","Quảng bá bài viết Facebook","Thiết lập chiến dịch Meta Ads cho bài viết, tiếp cận người dùng thật.",0,1,1000000),
          ("facebook","Chiến dịch tương tác bài viết Facebook","Tối ưu nội dung và quảng cáo để khuyến khích tương tác tự nhiên.",0,1,1000000),
          ("facebook","Quản lý và phản hồi bình luận Facebook","Theo dõi, phân loại và phản hồi bình luận thật theo quyền được cấp.",0,1,100000),
          ("facebook","Quảng cáo tăng nhận diện Fanpage","Chiến dịch quảng cáo chính thức nhằm tăng khả năng khám phá Trang.",0,1,1000000),
          ("facebook","Chiến dịch thu hút người theo dõi Trang","Quảng bá Trang tới nhóm đối tượng phù hợp; không mua người theo dõi ảo.",0,1,1000000),
          ("facebook","Phát triển thương hiệu trang cá nhân","Tư vấn nội dung, định vị hồ sơ và kế hoạch phát triển người xem thật.",0,1,100000),
          ("facebook","Phát triển cộng đồng nhóm Facebook","Xây dựng nội dung, hoạt động và quy trình thu hút thành viên tự nguyện.",0,1,100000),
          ("facebook","Kiểm duyệt và chăm sóc bình luận Facebook","Quản lý hội thoại, lọc spam và hỗ trợ chăm sóc khách hàng.",0,1,100000),
          ("facebook","Quản lý danh tiếng và đánh giá Trang","Theo dõi phản hồi khách hàng và hỗ trợ quy trình xử lý đánh giá minh bạch.",0,1,100000),
          ("facebook","Quảng bá và phân phối nội dung Facebook","Lập kế hoạch phân phối nội dung qua các kênh quảng cáo hợp lệ.",0,1,1000000),
          ("facebook","Vận hành và kiểm duyệt livestream Facebook","Chuẩn bị kịch bản, điều phối và kiểm duyệt phiên phát trực tiếp.",0,1,100000),
          ("facebook","Quảng cáo video Facebook","Thiết lập chiến dịch video ads và báo cáo lượt xem thực tế.",0,1,1000000),
          ("facebook","Sản xuất và tối ưu Story Facebook","Thiết kế, lên lịch và tối ưu nội dung Story.",0,1,100000),
          ("facebook","Gói nội dung và quảng cáo Facebook nâng cao","Gói triển khai nội dung kết hợp quảng cáo, có báo cáo hiệu quả.",0,1,1000000),
          ("facebook","Gói chăm sóc hội thoại Facebook nâng cao","Thiết lập quy trình chăm sóc, phản hồi và phân loại bình luận.",0,1,100000),
          # Instagram
          ("instagram","Quảng bá bài viết Instagram","Chạy quảng cáo bài viết Instagram tới đối tượng thật.",0,1,1000000),
          ("instagram","Chiến dịch phát triển người theo dõi Instagram","Tối ưu hồ sơ và quảng bá nội dung để thu hút người theo dõi tự nguyện.",0,1,1000000),
          ("instagram","Quản lý bình luận Instagram","Theo dõi, phân loại và phản hồi bình luận thật.",0,1,100000),
          ("instagram","Quảng cáo lượt xem video Instagram","Quảng bá Reels/video qua công cụ quảng cáo chính thức.",0,1,1000000),
          ("instagram","Phân phối lại nội dung Instagram","Tư vấn chiến lược chia sẻ lại nội dung và hợp tác nhà sáng tạo.",0,1,100000),
          ("instagram","Sản xuất và tối ưu Story Instagram","Thiết kế Story, lập lịch và tối ưu nội dung.",0,1,100000),
          ("instagram","Vận hành livestream Instagram","Hỗ trợ kịch bản, kiểm duyệt và quảng bá livestream.",0,1,100000),
          # TikTok
          ("tiktok","Quảng bá video TikTok","Chạy chiến dịch quảng cáo video tới người xem thật.",0,1,1000000),
          ("tiktok","Chiến dịch phát triển kênh TikTok","Tư vấn định hướng kênh và quảng bá để thu hút người theo dõi tự nguyện.",0,1,1000000),
          ("tiktok","Quản lý bình luận video TikTok","Kiểm duyệt, phân loại và hỗ trợ phản hồi bình luận.",0,1,100000),
          ("tiktok","TikTok video views campaign","Thiết lập quảng cáo video và đo lường lượt xem thực tế.",0,1,1000000),
          ("tiktok","Quảng bá chia sẻ video TikTok","Phân phối nội dung qua quảng cáo và hợp tác nhà sáng tạo.",0,1,1000000),
          ("tiktok","Vận hành livestream TikTok","Hỗ trợ kịch bản, điều phối và kiểm duyệt livestream.",0,1,100000),
          ("tiktok","Chăm sóc tương tác TikTok","Quản lý bình luận, câu hỏi và phản hồi từ người xem thật.",0,1,100000),
          ("tiktok","Tối ưu nội dung lưu video TikTok","Tư vấn nội dung hữu ích, cấu trúc video và lời kêu gọi lưu tự nhiên.",0,1,100000),
          ("tiktok","Tối ưu tải xuống và chia sẻ video TikTok","Tư vấn định dạng, bản quyền và khả năng chia sẻ nội dung.",0,1,100000),
          ("tiktok","Chiến lược tái sử dụng nội dung TikTok","Lên kế hoạch tái biên tập và phân phối lại nội dung.",0,1,100000),
          ("tiktok","Quảng bá livestream TikTok","Thiết lập quảng cáo và kế hoạch thu hút người xem thật.",0,1,1000000),
          ("tiktok","Kiểm duyệt bình luận livestream TikTok","Lọc spam, quản lý câu hỏi và hỗ trợ tương tác trực tiếp.",0,1,100000),
          ("tiktok","Quảng bá sự kiện LIVE/PK TikTok","Truyền thông sự kiện LIVE/PK; không can thiệp điểm số hoặc lượt tặng ảo.",0,1,1000000),
          # Telegram
          ("telegram","Phát triển thành viên Telegram tự nguyện","Quảng bá kênh và tối ưu nội dung để thu hút thành viên thật, tự nguyện.",0,1,1000000),
        ]
        c.executemany("INSERT INTO services(platform,name,description,price,min_qty,max_qty) VALUES(?,?,?,?,?,?)", examples)
        c.execute("INSERT INTO app_settings(key,value) VALUES('service_catalog_version','15') ON CONFLICT(key) DO UPDATE SET value='15'")
    c.commit(); c.close()

def login_required(f):
    @wraps(f)
    def w(*a, **kw):
        if not session.get("uid"): return redirect(url_for("login"))
        return f(*a, **kw)
    return w

def admin_required(f):
    @wraps(f)
    def w(*a, **kw):
        if session.get("role") != "admin":
            flash("Bạn không có quyền truy cập.", "error")
            return redirect(url_for("home"))
        return f(*a, **kw)
    return w

@app.context_processor
def globals_():
    return {"platforms": PLATFORMS, "current_year": datetime.now().year}

@app.route("/")
def home():
    if not session.get("uid"):
        # No separate pre-login landing page: open the service catalogue directly.
        return redirect(url_for("buff"))
    c = conn()
    user = c.execute("SELECT * FROM users WHERE id=?", (session["uid"],)).fetchone()
    recent = c.execute("""SELECT o.*,s.name service_name,s.platform FROM orders o
      JOIN services s ON s.id=o.service_id WHERE o.user_id=? ORDER BY o.id DESC LIMIT 7""",(user["id"],)).fetchall()
    stats = c.execute("SELECT status,COUNT(*) n FROM orders WHERE user_id=? GROUP BY status",(user["id"],)).fetchall()
    order_summary = c.execute("""SELECT COUNT(*) total_orders,
      COALESCE(SUM(CASE WHEN status='approved' THEN 1 ELSE 0 END),0) approved_orders,
      COALESCE(SUM(CASE WHEN status='pending' THEN 1 ELSE 0 END),0) pending_orders,
      COALESCE(SUM(CASE WHEN status='rejected' THEN 1 ELSE 0 END),0) rejected_orders,
      COALESCE(SUM(total),0) total_value FROM orders WHERE user_id=?""",(user["id"],)).fetchone()
    deposit_summary = c.execute("""SELECT COUNT(*) total,
      COALESCE(SUM(CASE WHEN status='pending' THEN 1 ELSE 0 END),0) pending,
      COALESCE(SUM(CASE WHEN status='approved' THEN amount ELSE 0 END),0) approved_amount
      FROM deposits WHERE user_id=?""",(user["id"],)).fetchone()
    service_count = c.execute("SELECT COUNT(*) FROM services WHERE active=1").fetchone()[0]
    c.close()
    return render_template("home.html", user=user, recent=recent, stats=stats,
      order_summary=order_summary, deposit_summary=deposit_summary, service_count=service_count)

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        u=request.form.get("username","").strip()
        p=request.form.get("password","")
        if len(u)<3 or len(p)<8: flash("Tên đăng nhập cần từ 3 ký tự, mật khẩu từ 8 ký tự.", "error")
        else:
            try:
                phone=request.form.get("phone", "").strip()
                conn().execute("INSERT INTO users(username,password_hash,phone,created_at) VALUES(?,?,?,?)",
                               (u,generate_password_hash(p),phone,datetime.utcnow().isoformat()))
                conn().commit(); flash("Đăng ký thành công. Mời đăng nhập.", "success")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError: flash("Tên đăng nhập đã tồn tại.", "error")
    return render_template("auth.html", mode="register")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method=="POST":
        u=request.form.get("username","").strip()
        p=request.form.get("password","")
        row=conn().execute("SELECT * FROM users WHERE username=?",(u,)).fetchone()
        if row and check_password_hash(row["password_hash"],p):
            session.clear(); session.update(uid=row["id"], username=row["username"], role=row["role"])
            return redirect(url_for("home"))
        flash("Tên đăng nhập hoặc mật khẩu không đúng.", "error")
    return render_template("auth.html", mode="login")

@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        flash("Khôi phục qua SMS/OTP chưa thể gửi vì hệ thống chưa được cấu hình nhà cung cấp SMS. Chưa có mã OTP nào được gửi hoặc mật khẩu nào bị thay đổi.", "error")
    return render_template("forgot_password.html")

@app.route("/logout")
def logout():
    session.clear(); return redirect(url_for("login"))

@app.route("/deposit", methods=["GET", "POST"])
@login_required
def deposit():
    c=conn()
    now_dt=datetime.utcnow()
    c.execute("UPDATE deposits SET status='expired' WHERE status='pending' AND expires_at IS NOT NULL AND expires_at<=?", (now_dt.isoformat(),))
    c.commit()
    bank={r["key"]:r["value"] for r in c.execute("SELECT key,value FROM app_settings").fetchall()}
    if request.method == "POST":
        amount=request.form.get("amount",type=int)
        if not amount or amount < 100000 or amount > 10000000:
            flash("Số tiền nạp tối thiểu 100.000đ và tối đa 10.000.000đ.","error")
        elif not all(bank.get(k) for k in ("bank_bin","account_no","account_name")):
            flash("Admin chưa cấu hình thông tin ngân hàng nhận tiền.","error")
        else:
            code="ON"+secrets.token_hex(4).upper()
            now_dt=datetime.utcnow()
            now=now_dt.isoformat()
            expires=(now_dt+timedelta(minutes=10)).isoformat()
            c.execute("INSERT INTO deposits(user_id,amount,transfer_code,created_at,expires_at) VALUES(?,?,?,?,?)",(session["uid"],amount,code,now,expires))
            c.commit()
            return redirect(url_for("deposit_detail",did=c.execute("SELECT last_insert_rowid()").fetchone()[0]))
    rows=c.execute("SELECT * FROM deposits WHERE user_id=? ORDER BY id DESC LIMIT 30",(session["uid"],)).fetchall()
    return render_template("deposit.html", bank=bank, deposits=rows)

@app.route("/deposit/<int:did>")
@login_required
def deposit_detail(did):
    c=conn()
    d=c.execute("SELECT * FROM deposits WHERE id=? AND user_id=?",(did,session["uid"])).fetchone()
    if not d: return "Not found",404
    if d["status"]=="pending" and d["expires_at"] and d["expires_at"]<=datetime.utcnow().isoformat():
        c.execute("UPDATE deposits SET status='expired' WHERE id=? AND status='pending'",(did,)); c.commit()
        d=c.execute("SELECT * FROM deposits WHERE id=?",(did,)).fetchone()
    bank={r["key"]:r["value"] for r in c.execute("SELECT key,value FROM app_settings").fetchall()}
    qr=""
    if d["status"]=="pending" and all(bank.get(k) for k in ("bank_bin","account_no","account_name")):
        qr=f"https://img.vietqr.io/image/{quote(bank['bank_bin'])}-{quote(bank['account_no'])}-compact2.png?amount={d['amount']}&addInfo={quote(d['transfer_code'])}&accountName={quote(bank['account_name'])}"
    return render_template("deposit_detail.html",d=d,bank=bank,qr=qr)

@app.route("/admin/deposit-settings",methods=["POST"])
@login_required
@admin_required
def deposit_settings():
    vals={"bank_bin":request.form.get("bank_bin","").strip(),"bank_name":request.form.get("bank_name","").strip(),"account_no":request.form.get("account_no","").strip(),"account_name":request.form.get("account_name","").strip()}
    if not all(vals.values()): flash("Vui lòng điền đầy đủ thông tin ngân hàng.","error")
    else:
        c=conn()
        for k,v in vals.items(): c.execute("INSERT INTO app_settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(k,v))
        c.commit(); flash("Đã lưu thông tin ngân hàng nhận tiền.","success")
    return redirect(url_for("admin")+"#deposit-management")

@app.route("/admin/deposit/<int:did>/<action>",methods=["POST"])
@login_required
@admin_required
def admin_deposit(did,action):
    if action not in ("approve","reject"): return "Bad request",400
    c=conn(); c.execute("BEGIN IMMEDIATE")
    d=c.execute("SELECT * FROM deposits WHERE id=?",(did,)).fetchone()
    if not d or d["status"]!="pending":
        c.rollback(); flash("Yêu cầu không còn chờ duyệt hoặc đã được xử lý.","error"); return redirect(url_for("admin")+"#deposit-management")
    now=datetime.utcnow().isoformat(); note=request.form.get("note","")[:500]
    if d["expires_at"] and d["expires_at"]<=now:
        c.execute("UPDATE deposits SET status='expired' WHERE id=? AND status='pending'",(did,))
        c.commit(); flash("Mã QR đã hết hạn sau 10 phút. Khách cần tạo yêu cầu nạp mới; nếu đã chuyển tiền, hãy đối chiếu ngân hàng và xử lý hỗ trợ riêng.","error")
        return redirect(url_for("admin")+"#deposit-management")
    if action=="approve":
        c.execute("UPDATE deposits SET status='approved',admin_id=?,admin_note=?,reviewed_at=? WHERE id=? AND status='pending'",(session["uid"],note,now,did))
        if c.execute("SELECT changes()").fetchone()[0] != 1:
            c.rollback(); flash("Yêu cầu đã được xử lý trước đó.","error"); return redirect(url_for("admin")+"#deposit-management")
        c.execute("UPDATE users SET balance=balance+? WHERE id=?",(d["amount"],d["user_id"]))
        c.execute("INSERT INTO ledger(user_id,amount,kind,memo,created_at) VALUES(?,?,?,?,?)",(d["user_id"],d["amount"],"deposit",f"Nạp tiền #{did} - {d['transfer_code']}",now))
        msg="Đã duyệt và cộng tiền. Hãy chỉ duyệt sau khi xác nhận tiền vào ngân hàng thực tế."
    else:
        c.execute("UPDATE deposits SET status='rejected',admin_id=?,admin_note=?,reviewed_at=? WHERE id=? AND status='pending'",(session["uid"],note,now,did)); msg="Đã từ chối yêu cầu nạp tiền."
    c.commit(); flash(msg,"success"); return redirect(url_for("admin")+"#deposit-management")

@app.route("/buff")
def buff():
    return render_template("buff.html")

@app.route("/campaign", methods=["GET", "POST"])
def campaign():
    if request.method == "POST" and not session.get("uid"):
        flash("Vui lòng đăng nhập để gửi yêu cầu chiến dịch.", "error")
        return redirect(url_for("login", next=url_for("campaign")))
    c=conn()
    if request.method == "POST":
        platform=request.form.get("platform", "")
        objective=request.form.get("objective", "").strip()
        target=request.form.get("target_url", "").strip()
        audience=request.form.get("audience", "").strip()[:500]
        budget=request.form.get("budget", type=int)
        note=request.form.get("note", "").strip()[:1000]
        if platform not in PLATFORMS or not objective or not target.startswith(("https://", "http://")) or not budget or budget < 100000:
            flash("Vui lòng kiểm tra nền tảng, liên kết và ngân sách (tối thiểu 100.000đ).", "error")
        else:
            now=datetime.utcnow().isoformat()
            c.execute("INSERT INTO promotion_requests(user_id,platform,objective,target_url,audience,budget,note,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",(session["uid"],platform,objective,target,audience,budget,note,now,now))
            c.commit(); flash("Đã gửi yêu cầu chiến dịch. Admin sẽ tư vấn mục tiêu, dự toán và xác nhận trước khi chạy quảng cáo.","success")
            return redirect(url_for("campaign"))
    requests=c.execute("SELECT * FROM promotion_requests WHERE user_id=? ORDER BY id DESC LIMIT 30",(session["uid"],)).fetchall() if session.get("uid") else []
    return render_template("campaign.html",requests=requests)

@app.route("/app-web", methods=["GET", "POST"])
def app_web():
    if request.method == "POST" and not session.get("uid"):
        flash("Vui lòng đăng nhập để gửi yêu cầu App/Web.", "error")
        return redirect(url_for("login", next=url_for("app_web")))
    if request.method == "POST":
        typ=request.form.get("request_type", "").strip()
        desc=request.form.get("description", "").strip()[:2000]
        budget=request.form.get("budget", type=int) or 0
        if typ not in ("Thiết kế website", "Phát triển ứng dụng", "Tư vấn quảng bá") or len(desc)<10 or budget<0:
            flash("Vui lòng nhập loại yêu cầu và mô tả tối thiểu 10 ký tự.","error")
        else:
            conn().execute("INSERT INTO app_requests(user_id,request_type,description,budget,created_at) VALUES(?,?,?,?,?)",(session["uid"],typ,desc,budget,datetime.utcnow().isoformat()))
            conn().commit(); flash("Đã gửi yêu cầu. Bộ phận hỗ trợ sẽ liên hệ báo giá.","success"); return redirect(url_for("app_web"))
    rows=conn().execute("SELECT * FROM app_requests WHERE user_id=? ORDER BY id DESC LIMIT 30",(session["uid"],)).fetchall() if session.get("uid") else []
    return render_template("app_web.html",requests=rows)

@app.route("/telegram-keywords", methods=["GET", "POST"])
def telegram_keywords():
    if request.method == "POST" and not session.get("uid"):
        flash("Vui lòng đăng nhập để gửi yêu cầu báo giá.", "error")
        return redirect(url_for("login", next=url_for("telegram_keywords")))
    c=conn()
    if request.method == "POST":
        keyword=request.form.get("keyword", "").strip()[:120]
        target=request.form.get("target_url", "").strip()[:500]
        description=request.form.get("description", "").strip()[:1000]
        if len(keyword)<2 or not target.startswith(("https://", "http://")):
            flash("Nhập từ khóa và liên kết Telegram hợp lệ.", "error")
        else:
            c.execute("INSERT INTO telegram_keyword_requests(user_id,keyword,target_url,description,created_at) VALUES(?,?,?,?,?)", (session["uid"],keyword,target,description,datetime.utcnow().isoformat()))
            c.commit(); flash("Đã gửi từ khóa. Admin sẽ xem xét và gửi báo giá; chưa trừ số dư.", "success")
            return redirect(url_for("telegram_keywords"))
    rows=c.execute("SELECT * FROM telegram_keyword_requests WHERE user_id=? ORDER BY id DESC",(session["uid"],)).fetchall() if session.get("uid") else []
    return render_template("telegram_keywords.html", requests=rows)

@app.route("/telegram-keywords/<int:rid>/accept", methods=["POST"])
@login_required
def accept_keyword_quote(rid):
    c=conn(); c.execute("BEGIN IMMEDIATE")
    r=c.execute("SELECT * FROM telegram_keyword_requests WHERE id=? AND user_id=?",(rid,session["uid"])).fetchone()
    if not r or r["status"]!="quoted":
        c.rollback(); flash("Báo giá không còn hiệu lực.", "error")
    else:
        u=c.execute("SELECT balance FROM users WHERE id=?",(session["uid"],)).fetchone()
        if u["balance"]<r["quoted_price"]:
            c.rollback(); flash("Số dư không đủ. Hãy nạp tiền trước khi xác nhận báo giá.", "error")
        else:
            now=datetime.utcnow().isoformat()
            c.execute("UPDATE users SET balance=balance-? WHERE id=?",(r["quoted_price"],session["uid"]))
            c.execute("UPDATE telegram_keyword_requests SET status='accepted',accepted_at=? WHERE id=? AND status='quoted'",(now,rid))
            c.execute("INSERT INTO ledger(user_id,amount,kind,memo,created_at) VALUES(?,?,?,?,?)",(session["uid"],-r["quoted_price"],"keyword_order",f"Xác nhận báo giá từ khóa Telegram #{rid}",now))
            c.commit(); flash("Đã xác nhận báo giá và trừ số dư. Admin sẽ triển khai theo phạm vi đã thống nhất.", "success")
    return redirect(url_for("telegram_keywords"))

@app.route("/refund/<int:oid>", methods=["POST"])
@login_required
def request_refund(oid):
    c=conn(); c.execute("BEGIN IMMEDIATE")
    order=c.execute("SELECT * FROM orders WHERE id=? AND user_id=?",(oid,session["uid"])).fetchone()
    if not order or order["status"]!="approved":
        c.rollback(); flash("Chỉ có thể yêu cầu hoàn tiền cho đơn đã duyệt và chưa hoàn.","error")
        return redirect(url_for("account"))
    reason=request.form.get("reason","").strip()[:500]
    if len(reason)<5:
        c.rollback(); flash("Vui lòng ghi rõ lý do hoàn tiền (ít nhất 5 ký tự).","error")
        return redirect(url_for("account"))
    try:
        c.execute("INSERT INTO refund_requests(user_id,order_id,amount,reason,created_at) VALUES(?,?,?,?,?)",
                  (session["uid"],oid,order["total"],reason,datetime.utcnow().isoformat()))
        c.commit(); flash("Đã gửi yêu cầu. Số dư chỉ được cộng sau khi Admin duyệt.","success")
    except sqlite3.IntegrityError:
        c.rollback(); flash("Đơn này đã có yêu cầu hoàn tiền.","error")
    return redirect(url_for("account"))

@app.route("/account")
@login_required
def account():
    c=conn(); user=c.execute("SELECT * FROM users WHERE id=?",(session["uid"],)).fetchone()
    deposits=c.execute("SELECT * FROM deposits WHERE user_id=? ORDER BY id DESC LIMIT 10",(session["uid"],)).fetchall()
    ledger=c.execute("SELECT * FROM ledger WHERE user_id=? ORDER BY id DESC LIMIT 15",(session["uid"],)).fetchall()
    campaigns=c.execute("SELECT * FROM promotion_requests WHERE user_id=? ORDER BY id DESC LIMIT 10",(session["uid"],)).fetchall()
    orders=c.execute("SELECT o.*,s.name service_name FROM orders o JOIN services s ON s.id=o.service_id WHERE o.user_id=? ORDER BY o.id DESC LIMIT 30",(session["uid"],)).fetchall()
    refunds=c.execute("SELECT * FROM refund_requests WHERE user_id=? ORDER BY id DESC",(session["uid"],)).fetchall()
    refund_by_order={r["order_id"]:r for r in refunds}
    return render_template("account.html",user=user,deposits=deposits,ledger=ledger,campaigns=campaigns,orders=orders,refund_by_order=refund_by_order)

@app.route("/platform/<key>")
def platform(key):
    if key not in PLATFORMS: return "Not found",404
    services=conn().execute("SELECT * FROM services WHERE platform=? AND active=1 ORDER BY id DESC",(key,)).fetchall()
    server_rows=conn().execute("SELECT ss.*,p.name provider_name FROM service_servers ss LEFT JOIN api_providers p ON p.id=ss.provider_id WHERE ss.active=1 AND ss.service_id IN (SELECT id FROM services WHERE platform=? AND active=1) ORDER BY ss.id",(key,)).fetchall()
    servers_by_service={}
    for row in server_rows: servers_by_service.setdefault(row["service_id"],[]).append(row)
    upgrades=conn().execute("SELECT * FROM upgrade_requests WHERE user_id=? AND platform=? ORDER BY id DESC",(session["uid"],key)).fetchall() if session.get("uid") else []
    return render_template("platform.html", key=key, services=services, upgrades=upgrades, servers_by_service=servers_by_service)

@app.route("/order",methods=["POST"])
@login_required
def order():
    sid=request.form.get("service_id",type=int); qty=request.form.get("quantity",type=int)
    server_id=request.form.get("server_id",type=int)
    target=request.form.get("target","").strip()
    note=request.form.get("customer_note","").strip()[:1000]
    c=conn()
    s=c.execute("SELECT * FROM services WHERE id=? AND active=1",(sid,)).fetchone() if sid else None
    server=c.execute("SELECT * FROM service_servers WHERE id=? AND service_id=? AND active=1",(server_id,sid)).fetchone() if server_id and sid else None
    min_qty=server["min_qty"] if server else (s["min_qty"] if s else 1)
    max_qty=server["max_qty"] if server else (s["max_qty"] if s else 0)
    unit_price=server["sale_price"] if server else (s["price"] if s else 0)
    unit_cost=server["cost_price"] if server else (s["cost_price"] if s else 0)
    if not s or (server_id and not server) or not target.startswith(("https://", "http://")) or not qty or qty<min_qty or qty>max_qty:
        flash("Thông tin đơn chưa hợp lệ.", "error"); return redirect(request.referrer or url_for("home"))
    total=unit_price*qty
    c=conn(); c.execute("BEGIN IMMEDIATE")
    u=c.execute("SELECT balance FROM users WHERE id=?",(session["uid"],)).fetchone()
    if total>u["balance"]:
        c.rollback(); flash("Số dư không đủ. Đơn chưa được tạo.", "error")
        return redirect(request.referrer or url_for("home"))
    now=datetime.utcnow().isoformat()
    c.execute("UPDATE users SET balance=balance-? WHERE id=?",(total,session["uid"]))
    c.execute("INSERT INTO orders(user_id,service_id,target,quantity,total,status,note,created_at,updated_at,unit_price_snapshot,unit_cost_snapshot,server_code_snapshot) VALUES(?,?,?,?,?,'pending',?,?,?,?,?,?)",
              (session["uid"],sid,target,qty,total,note,now,now,unit_price,unit_cost,(server["server_code"] if server else "Mặc định")))
    c.execute("INSERT INTO ledger(user_id,amount,kind,memo,created_at) VALUES(?,?,?,?,?)",
              (session["uid"],-total,"hold","Giữ tiền chờ duyệt đơn",now))
    c.commit(); flash("Đã gửi đơn. Số dư được giữ trong lúc chờ Admin duyệt.", "success")
    return redirect(url_for("home"))

@app.route("/upgrade",methods=["POST"])
@login_required
def upgrade():
    key=request.form.get("platform",""); label=request.form.get("account_label","").strip()
    package=request.form.get("package_name","").strip()
    days=request.form.get("duration_days",type=int); price=request.form.get("price",type=int)
    if key not in PLATFORMS or not label or not package or not days or days<1 or price is None or price<0:
        flash("Thông tin yêu cầu nâng cấp không hợp lệ.", "error")
        return redirect(url_for("platform",key=key if key in PLATFORMS else "facebook"))
    c=conn(); c.execute("BEGIN IMMEDIATE")
    u=c.execute("SELECT balance FROM users WHERE id=?",(session["uid"],)).fetchone()
    if price>u["balance"]:
        c.rollback(); flash("Số dư không đủ.", "error"); return redirect(url_for("platform",key=key))
    now=datetime.utcnow().isoformat()
    c.execute("UPDATE users SET balance=balance-? WHERE id=?",(price,session["uid"]))
    c.execute("INSERT INTO upgrade_requests(user_id,platform,account_label,package_name,duration_days,total,status,created_at) VALUES(?,?,?,?,?,?,'pending',?)",
              (session["uid"],key,label,package,days,price,now))
    c.execute("INSERT INTO ledger(user_id,amount,kind,memo,created_at) VALUES(?,?,?,?,?)",
              (session["uid"],-price,"hold","Giữ tiền chờ duyệt nâng cấp",now))
    c.commit(); flash("Yêu cầu nâng cấp đã gửi, chờ Admin duyệt.", "success")
    return redirect(url_for("platform",key=key))

def safe_drive_backup_list():
    if not drive_is_configured(): return []
    try: return list_backups(15)
    except Exception:
        app.logger.exception("Không lấy được danh sách backup Google Drive")
        return []

@app.get("/admin/revision")
@login_required
@admin_required
def admin_revision():
    """Cheap database-file revision token used by the Admin live refresh poller."""
    paths = [DB, DB + "-wal"]
    parts = []
    for path in paths:
        try:
            stat = os.stat(path)
            parts.append(f"{path}:{stat.st_size}:{stat.st_mtime_ns}")
        except OSError:
            parts.append(f"{path}:missing")
    token = hashlib.sha256("|".join(parts).encode()).hexdigest()[:20]
    return {"revision": token, "server_time": datetime.utcnow().isoformat() + "Z"}


@app.route("/admin")
@login_required
@admin_required
def admin():
    c=conn()
    users=c.execute("SELECT id,username,role,balance,created_at FROM users ORDER BY id DESC").fetchall()
    orders=c.execute("""SELECT o.*,u.username,s.name service_name,s.platform FROM orders o
      JOIN users u ON u.id=o.user_id JOIN services s ON s.id=o.service_id
      ORDER BY CASE WHEN o.status='pending' THEN 0 ELSE 1 END,o.id DESC LIMIT 150""").fetchall()
    upgrades=c.execute("""SELECT r.*,u.username FROM upgrade_requests r JOIN users u ON u.id=r.user_id
      ORDER BY CASE WHEN r.status='pending' THEN 0 ELSE 1 END,r.id DESC LIMIT 100""").fetchall()
    services=c.execute("SELECT * FROM services ORDER BY platform,id DESC").fetchall()
    service_servers=c.execute("SELECT ss.*,s.name service_name,p.name provider_name FROM service_servers ss JOIN services s ON s.id=ss.service_id LEFT JOIN api_providers p ON p.id=ss.provider_id ORDER BY ss.id DESC").fetchall()
    promotions=c.execute("SELECT p.*,u.username FROM promotion_requests p JOIN users u ON u.id=p.user_id ORDER BY CASE WHEN p.status='pending' THEN 0 ELSE 1 END,p.id DESC LIMIT 150").fetchall()
    app_requests=c.execute("SELECT a.*,u.username FROM app_requests a JOIN users u ON u.id=a.user_id ORDER BY a.id DESC LIMIT 100").fetchall()
    keyword_requests=c.execute("SELECT k.*,u.username FROM telegram_keyword_requests k JOIN users u ON u.id=k.user_id ORDER BY CASE WHEN k.status='pending' THEN 0 ELSE 1 END,k.id DESC LIMIT 150").fetchall()
    payables=c.execute("SELECT * FROM supplier_payables ORDER BY id DESC LIMIT 100").fetchall()
    refund_requests=c.execute("SELECT r.*,u.username,o.total order_total,o.target FROM refund_requests r JOIN users u ON u.id=r.user_id JOIN orders o ON o.id=r.order_id ORDER BY CASE WHEN r.status='pending' THEN 0 ELSE 1 END,r.id DESC LIMIT 150").fetchall()
    totals=c.execute("SELECT COUNT(*) orders,COALESCE(SUM(total),0) volume FROM orders").fetchone()
    finance=c.execute("""SELECT COUNT(*) order_count, COALESCE(SUM(total),0) revenue,
      COALESCE(SUM(unit_cost_snapshot*quantity),0) cost,
      COALESCE(SUM(total-unit_cost_snapshot*quantity),0) gross_profit
      FROM orders o WHERE o.status='approved' AND NOT EXISTS (SELECT 1 FROM refund_requests r WHERE r.order_id=o.id AND r.status='approved')""").fetchone()
    finance_by_service=c.execute("""SELECT s.platform,s.name,COUNT(o.id) order_count,
      COALESCE(SUM(o.total),0) revenue,COALESCE(SUM(o.unit_cost_snapshot*o.quantity),0) cost,
      COALESCE(SUM(o.total-o.unit_cost_snapshot*o.quantity),0) profit
      FROM orders o JOIN services s ON s.id=o.service_id WHERE o.status='approved' AND NOT EXISTS (SELECT 1 FROM refund_requests r WHERE r.order_id=o.id AND r.status='approved')
      GROUP BY s.id ORDER BY revenue DESC LIMIT 100""").fetchall()
    pending=c.execute("SELECT COUNT(*) n FROM orders WHERE status='pending'").fetchone()["n"]
    providers=c.execute("SELECT id,name,platform,base_url,api_style,notes,enabled,connection_state,created_at,updated_at,CASE WHEN api_token_enc!='' THEN 1 ELSE 0 END has_token FROM api_providers ORDER BY id DESC").fetchall()
    c.execute("UPDATE deposits SET status='expired' WHERE status='pending' AND expires_at IS NOT NULL AND expires_at<=?",(datetime.utcnow().isoformat(),))
    c.commit()
    deposits=c.execute("SELECT d.*,u.username,a.username admin_username FROM deposits d JOIN users u ON u.id=d.user_id LEFT JOIN users a ON a.id=d.admin_id ORDER BY CASE WHEN d.status='pending' THEN 0 ELSE 1 END,d.id DESC LIMIT 150").fetchall()
    bank={r["key"]:r["value"] for r in c.execute("SELECT key,value FROM app_settings").fetchall()}
    return render_template("admin.html",users=users,orders=orders,upgrades=upgrades,services=services,totals=totals,pending=pending,providers=providers,deposits=deposits,bank=bank,promotions=promotions,app_requests=app_requests,keyword_requests=keyword_requests,payables=payables,refund_requests=refund_requests,finance=finance,finance_by_service=finance_by_service,service_servers=service_servers,drive_backup_configured=drive_is_configured(),drive_service_email=drive_service_email(),drive_backups=safe_drive_backup_list())

@app.route("/admin/backup", methods=["POST"])
@login_required
@admin_required
def download_database_backup():
    try:
        target = create_database_backup("onsocial-manual-backup")
    except Exception:
        app.logger.exception("Tạo bản sao lưu thủ công thất bại")
        flash("Không thể tạo bản sao lưu. Hãy kiểm tra dung lượng Persistent Disk và nhật ký Render.", "error")
        return redirect(url_for("admin") + "#apis-panel")
    return send_file(target, as_attachment=True, download_name=os.path.basename(target), mimetype="application/vnd.sqlite3")

@app.route("/admin/backup/google-drive", methods=["POST"])
@login_required
@admin_required
def upload_backup_to_google_drive():
    try:
        target = create_database_backup("onsocial-drive-manual")
        uploaded = upload_backup(target)
        flash("Đã tải bản sao lưu lên Google Drive: " + uploaded.get("name", os.path.basename(target)), "success")
    except Exception as exc:
        app.logger.exception("Tải bản sao lưu lên Google Drive thất bại")
        flash("Không thể sao lưu lên Google Drive: " + str(exc), "error")
    return redirect(url_for("admin") + "#apis-panel")

@app.route("/admin/backup/site", methods=["POST"])
@login_required
@admin_required
def download_full_site_backup():
    try:
        target = create_full_site_backup()
        return send_file(target, as_attachment=True, download_name=os.path.basename(target), mimetype="application/zip")
    except Exception as exc:
        app.logger.exception("Tạo full-site backup thất bại")
        flash("Không thể tạo bản sao lưu toàn bộ website: " + str(exc), "error")
        return redirect(url_for("admin") + "#apis-panel")

@app.route("/admin/backup/site/google-drive", methods=["POST"])
@login_required
@admin_required
def upload_full_site_backup_to_drive():
    try:
        target = create_full_site_backup()
        uploaded = upload_backup(target)
        flash("Đã tải bản sao lưu toàn bộ website lên Google Drive: " + uploaded.get("name", os.path.basename(target)), "success")
    except Exception as exc:
        app.logger.exception("Tải full-site backup lên Drive thất bại")
        flash("Không thể tải full-site backup lên Drive: " + str(exc), "error")
    return redirect(url_for("admin") + "#apis-panel")

@app.route("/admin/backup/site/google-drive/<file_id>", methods=["GET"])
@login_required
@admin_required
def download_full_site_backup_from_drive(file_id):
    try:
        content = download_backup(file_id)
        fd, path = tempfile.mkstemp(prefix="onsocial-full-site-drive-", suffix=".zip", dir=BACKUP_DIR)
        with os.fdopen(fd, "wb") as out:
            out.write(content)
        candidate = validate_full_site_archive(path)
        try: os.remove(candidate)
        except OSError: pass
        return send_file(path, as_attachment=True, download_name=os.path.basename(path), mimetype="application/zip")
    except Exception as exc:
        app.logger.exception("Tải full-site backup Drive thất bại")
        flash("Không thể tải gói sao lưu toàn bộ website: " + str(exc), "error")
        return redirect(url_for("admin") + "#apis-panel")

@app.route("/admin/restore-site", methods=["POST"])
@login_required
@admin_required
def restore_full_site_backup():
    upload = request.files.get("site_backup_file")
    if not upload or not upload.filename or not secure_filename(upload.filename).lower().endswith(".zip"):
        flash("Hãy chọn file full-site backup .zip hợp lệ.", "error")
        return redirect(url_for("admin") + "#apis-panel")
    fd, archive_path = tempfile.mkstemp(prefix="onsocial-site-restore-upload-", suffix=".zip", dir=BACKUP_DIR)
    os.close(fd)
    candidate = None
    try:
        upload.save(archive_path)
        candidate = validate_full_site_archive(archive_path)
        if os.path.exists(DB) and os.path.getsize(DB) > 0:
            safety = create_database_backup("onsocial-before-full-restore")
            if drive_is_configured():
                try: upload_backup(safety)
                except Exception: app.logger.exception("Không upload được safety backup trước full restore")
        active = g.pop("db", None)
        if active: active.close()
        os.replace(candidate, DB)
        candidate = None
        flash("Đã khôi phục database từ gói full-site. Mã nguồn/giao diện nằm trong ZIP; hãy giải nén source/ và triển khai lại qua GitHub/Render để khôi phục phiên bản mã nguồn.", "success")
    except Exception as exc:
        app.logger.exception("Khôi phục full-site backup thất bại")
        flash("Không thể khôi phục gói full-site: " + str(exc), "error")
    finally:
        for path in (archive_path, candidate):
            if path:
                try:
                    if os.path.exists(path): os.remove(path)
                except OSError: pass
    return redirect(url_for("admin") + "#apis-panel")

@app.route("/admin/backup/google-drive/<file_id>", methods=["GET"])
@login_required
@admin_required
def download_google_drive_backup(file_id):
    try:
        content = download_backup(file_id)
        # Validate SQLite bytes before offering the file for download.
        fd, path = tempfile.mkstemp(prefix="onsocial-drive-download-", suffix=".sqlite3", dir=BACKUP_DIR)
        with os.fdopen(fd, "wb") as output: output.write(content)
        check = sqlite3.connect(path)
        try:
            result = check.execute("PRAGMA integrity_check").fetchone()
            tables = {r[0] for r in check.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not result or result[0] != "ok" or "users" not in tables or "services" not in tables:
                raise ValueError("File trên Drive không phải bản sao lưu ON SOCIAL PRO hợp lệ.")
        finally: check.close()
        return send_file(path, as_attachment=True, download_name=os.path.basename(path), mimetype="application/vnd.sqlite3")
    except Exception as exc:
        app.logger.exception("Tải bản sao lưu Drive thất bại")
        flash("Không thể tải bản sao lưu Drive: " + str(exc), "error")
        return redirect(url_for("admin") + "#apis-panel")

@app.route("/admin/restore", methods=["POST"])
@login_required
@admin_required
def restore_database_backup():
    upload = request.files.get("backup_file")
    if not upload or not upload.filename:
        flash("Bạn chưa chọn file sao lưu .sqlite3.", "error")
        return redirect(url_for("admin") + "#apis-panel")
    filename = secure_filename(upload.filename).lower()
    if not filename.endswith((".sqlite3", ".db", ".sqlite")):
        flash("Chỉ chấp nhận file sao lưu SQLite (.sqlite3, .db, .sqlite).", "error")
        return redirect(url_for("admin") + "#apis-panel")
    os.makedirs(BACKUP_DIR, exist_ok=True)
    fd, candidate = tempfile.mkstemp(prefix="onsocial-restore-check-", suffix=".sqlite3", dir=BACKUP_DIR)
    os.close(fd)
    try:
        upload.save(candidate)
        check = sqlite3.connect(candidate, timeout=15)
        try:
            result = check.execute("PRAGMA integrity_check").fetchone()
            if not result or result[0] != "ok":
                raise ValueError("File sao lưu bị lỗi hoặc không phải cơ sở dữ liệu SQLite hợp lệ.")
            tables = {r[0] for r in check.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "users" not in tables or "services" not in tables:
                raise ValueError("File không đúng cấu trúc dữ liệu ON SOCIAL PRO.")
        finally:
            check.close()
        # Keep a safety snapshot of the live database before replacing it.
        if os.path.exists(DB) and os.path.getsize(DB) > 0:
            safety_copy = create_database_backup("onsocial-before-restore")
            if drive_is_configured():
                try:
                    upload_backup(safety_copy)
                except Exception:
                    app.logger.exception("Không tải được bản trước khôi phục lên Google Drive")
        active = g.pop("db", None)
        if active:
            active.close()
        os.replace(candidate, DB)
        flash("Đã khôi phục dữ liệu thành công. Hãy đăng nhập lại nếu phiên làm việc bị thay đổi.", "success")
    except Exception as exc:
        app.logger.exception("Khôi phục cơ sở dữ liệu thất bại")
        flash("Không thể khôi phục: " + str(exc), "error")
    finally:
        try:
            if os.path.exists(candidate): os.remove(candidate)
        except OSError: pass
    return redirect(url_for("admin") + "#apis-panel")

@app.get("/health")
def health_check():
    # Render can use this endpoint to determine whether the service is healthy.
    try:
        c = sqlite3.connect(DB, timeout=5)
        c.execute("SELECT 1").fetchone()
        c.close()
        return {"status": "ok", "database": "reachable"}, 200
    except Exception:
        app.logger.exception("Health check failed")
        return {"status": "error", "database": "unavailable"}, 503

@app.route("/admin/api-provider",methods=["POST"])
@login_required
@admin_required
def save_api_provider():
    pid=request.form.get("provider_id",type=int)
    name=request.form.get("name","").strip()[:100]
    key=request.form.get("platform","")
    base_url=request.form.get("base_url","").strip().rstrip("/")
    api_style=request.form.get("api_style","custom")
    token=request.form.get("api_token","").strip()
    notes=request.form.get("notes","").strip()[:1000]
    if not name or key not in (*PLATFORMS.keys(), "all") or not base_url.startswith("https://") or api_style not in ("official","partner_rest","oauth2","webhook","custom") or "hqlikes.com" in base_url.lower():
        flash("Chỉ lưu API HTTPS cho nền tảng/đối tác được phép. Không hỗ trợ API phân phối tương tác giả.","error")
        return redirect(url_for("admin")+"#api-integrations")
    now=datetime.utcnow().isoformat(); c=conn()
    if pid:
        old=c.execute("SELECT * FROM api_providers WHERE id=?",(pid,)).fetchone()
        if not old:
            flash("Không tìm thấy cấu hình API.","error")
            return redirect(url_for("admin")+"#api-integrations")
        encrypted=encrypt_secret(token) if token else old["api_token_enc"]
        c.execute("UPDATE api_providers SET name=?,platform=?,base_url=?,api_style=?,api_token_enc=?,notes=?,enabled=0,connection_state='not_verified',updated_at=? WHERE id=?",(name,key,base_url,api_style,encrypted,notes,now,pid))
    else:
        if not token:
            flash("Cần nhập API token khi tạo kết nối mới.","error")
            return redirect(url_for("admin")+"#api-integrations")
        c.execute("INSERT INTO api_providers(name,platform,base_url,api_style,api_token_enc,notes,enabled,connection_state,created_at,updated_at) VALUES(?,?,?,?,?,?,0,'not_verified',?,?)",(name,key,base_url,api_style,encrypt_secret(token),notes,now,now))
    c.commit()
    flash("Đã lưu cấu hình. Kết nối đang ở trạng thái chưa xác minh; chưa có lệnh API nào được gửi.","success")
    return redirect(url_for("admin")+"#api-integrations")

@app.route("/admin/api-provider/<int:pid>/toggle",methods=["POST"])
@login_required
@admin_required
def toggle_api_provider(pid):
    c=conn(); row=c.execute("SELECT * FROM api_providers WHERE id=?",(pid,)).fetchone()
    if not row:
        flash("Không tìm thấy cấu hình API.","error")
    elif row["connection_state"]!="verified":
        flash("Chưa thể bật: cần tích hợp đúng tài liệu API và kiểm thử thành công trước.","error")
    else:
        c.execute("UPDATE api_providers SET enabled=1-enabled,updated_at=? WHERE id=?",(datetime.utcnow().isoformat(),pid)); c.commit()
        flash("Đã cập nhật trạng thái kết nối.","success")
    return redirect(url_for("admin")+"#api-integrations")

@app.route("/admin/telegram-keyword/<int:rid>/quote", methods=["POST"])
@login_required
@admin_required
def admin_keyword_quote(rid):
    price=request.form.get("quoted_price",type=int)
    note=request.form.get("admin_note","").strip()[:500]
    if price is None or price<0:
        flash("Giá báo không hợp lệ.", "error")
    else:
        c=conn(); c.execute("UPDATE telegram_keyword_requests SET quoted_price=?,admin_note=?,status='quoted',quoted_at=? WHERE id=? AND status IN ('pending','quoted')",(price,note,datetime.utcnow().isoformat(),rid)); c.commit()
        flash("Đã gửi báo giá. Khách cần tự xác nhận; chưa trừ tiền.", "success")
    return redirect(url_for("admin")+"#keywords-panel")

@app.route("/admin/telegram-keyword/<int:rid>/<action>", methods=["POST"])
@login_required
@admin_required
def admin_keyword_status(rid, action):
    if action not in ("processing", "completed", "reject"): return "Bad request", 400
    c=conn(); c.execute("BEGIN IMMEDIATE")
    r=c.execute("SELECT * FROM telegram_keyword_requests WHERE id=?",(rid,)).fetchone()
    if not r or r["status"] not in ("accepted", "processing"):
        c.rollback(); flash("Yêu cầu chưa được khách xác nhận hoặc đã xử lý.", "error")
    elif action=="reject":
        now=datetime.utcnow().isoformat()
        c.execute("UPDATE telegram_keyword_requests SET status='rejected',admin_note=admin_note || ? WHERE id=?",(" | Admin từ chối sau xác nhận",rid))
        c.execute("UPDATE users SET balance=balance+? WHERE id=?",(r["quoted_price"],r["user_id"]))
        c.execute("INSERT INTO ledger(user_id,amount,kind,memo,created_at) VALUES(?,?,?,?,?)",(r["user_id"],r["quoted_price"],"refund",f"Hoàn tiền báo giá Telegram #{rid}",now))
        c.commit(); flash("Đã từ chối và hoàn lại số dư.", "success")
    else:
        c.execute("UPDATE telegram_keyword_requests SET status=? WHERE id=?",(action,rid)); c.commit()
        flash("Đã cập nhật tiến độ yêu cầu Telegram.", "success")
    return redirect(url_for("admin")+"#keywords-panel")

@app.route("/admin/supplier-payable", methods=["POST"])
@login_required
@admin_required
def add_supplier_payable():
    reference=request.form.get("reference","").strip()[:120]
    amount=request.form.get("amount",type=int)
    due=request.form.get("due_date","").strip()[:20]
    note=request.form.get("note","").strip()[:500]
    if not reference or amount is None or amount<0:
        flash("Vui lòng nhập mã đối soát và số tiền hợp lệ.", "error")
    else:
        conn().execute("INSERT INTO supplier_payables(reference,amount,due_date,note,created_at) VALUES(?,?,?,?,?)",(reference,amount,due,note,datetime.utcnow().isoformat())); conn().commit()
        flash("Đã ghi nhận công nợ nội bộ; chưa phải xác nhận thanh toán từ nhà cung cấp.", "success")
    return redirect(url_for("admin")+"#apis-panel")

@app.route("/admin/supplier-payable/<int:pid>/paid", methods=["POST"])
@login_required
@admin_required
def mark_supplier_paid(pid):
    conn().execute("UPDATE supplier_payables SET status='paid',paid_at=? WHERE id=? AND status='unpaid'",(datetime.utcnow().isoformat(),pid)); conn().commit()
    flash("Đã đánh dấu khoản công nợ là đã thanh toán.", "success")
    return redirect(url_for("admin")+"#apis-panel")

@app.route("/admin/promotion/<int:rid>/<action>", methods=["POST"])
@login_required
@admin_required
def admin_promotion(rid,action):
    if action not in ("contacted", "completed", "rejected"): return "Bad request",400
    c=conn(); c.execute("UPDATE promotion_requests SET status=?,admin_note=?,updated_at=? WHERE id=?",(action,request.form.get("admin_note","")[:500],datetime.utcnow().isoformat(),rid)); c.commit()
    flash("Đã cập nhật trạng thái yêu cầu chiến dịch.","success"); return redirect(url_for("admin")+"#campaigns-panel")

@app.route("/admin/app-request/<int:rid>/<action>", methods=["POST"])
@login_required
@admin_required
def admin_app_request(rid,action):
    if action not in ("contacted", "completed", "rejected"): return "Bad request",400
    conn().execute("UPDATE app_requests SET status=? WHERE id=?",(action,rid)); conn().commit()
    flash("Đã cập nhật yêu cầu App/Web.","success"); return redirect(url_for("admin")+"#apps-panel")

@app.route("/admin/order/<int:oid>/<action>",methods=["POST"])
@login_required
@admin_required
def admin_order(oid,action):
    c=conn(); c.execute("BEGIN IMMEDIATE")
    o=c.execute("SELECT * FROM orders WHERE id=?",(oid,)).fetchone()
    if not o or o["status"]!="pending":
        c.rollback(); flash("Đơn không còn ở trạng thái chờ duyệt.", "error"); return redirect(url_for("admin"))
    now=datetime.utcnow().isoformat()
    if action=="approve":
        c.execute("UPDATE orders SET status='approved',note=?,updated_at=? WHERE id=?",
                  (request.form.get("note","")[:500],now,oid))
        flash("Đã duyệt yêu cầu. Đây là bước duyệt quản trị; chưa tự gửi nhà cung cấp.", "success")
    elif action=="reject":
        c.execute("UPDATE orders SET status='rejected',note=?,updated_at=? WHERE id=?",
                  (request.form.get("note","")[:500],now,oid))
        c.execute("UPDATE users SET balance=balance+? WHERE id=?",(o["total"],o["user_id"]))
        c.execute("INSERT INTO ledger(user_id,amount,kind,memo,created_at) VALUES(?,?,?,?,?)",
                  (o["user_id"],o["total"],"refund",f"Hoàn tiền đơn #{oid}",now))
        flash("Đã từ chối và hoàn số dư.", "success")
    c.commit(); return redirect(url_for("admin"))

@app.route("/admin/upgrade/<int:rid>/<action>",methods=["POST"])
@login_required
@admin_required
def admin_upgrade(rid,action):
    c=conn(); c.execute("BEGIN IMMEDIATE")
    r=c.execute("SELECT * FROM upgrade_requests WHERE id=?",(rid,)).fetchone()
    if not r or r["status"]!="pending":
        c.rollback(); flash("Yêu cầu không còn chờ duyệt.", "error"); return redirect(url_for("admin"))
    if action=="approve": c.execute("UPDATE upgrade_requests SET status='approved' WHERE id=?",(rid,))
    elif action=="reject":
        c.execute("UPDATE upgrade_requests SET status='rejected' WHERE id=?",(rid,))
        c.execute("UPDATE users SET balance=balance+? WHERE id=?",(r["total"],r["user_id"]))
        c.execute("INSERT INTO ledger(user_id,amount,kind,memo,created_at) VALUES(?,?,?,?,?)",
                  (r["user_id"],r["total"],"refund",f"Hoàn tiền yêu cầu nâng cấp #{rid}",datetime.utcnow().isoformat()))
    c.commit(); flash("Đã xử lý yêu cầu nâng cấp.", "success"); return redirect(url_for("admin"))

@app.route("/admin/balance",methods=["POST"])
@login_required
@admin_required
def balance():
    uid=request.form.get("user_id",type=int); amount=request.form.get("amount",type=int)
    action=request.form.get("action","add"); memo=request.form.get("memo","").strip()[:300]
    if not uid or amount is None or amount<=0 or action not in ("add","subtract") or len(memo)<5:
        flash("Chọn thành viên, nhập số tiền dương và ghi rõ lý do (ít nhất 5 ký tự).","error")
        return redirect(url_for("admin")+"#members-panel")
    delta=amount if action=="add" else -amount
    c=conn(); c.execute("BEGIN IMMEDIATE")
    user=c.execute("SELECT id,balance,username FROM users WHERE id=?",(uid,)).fetchone()
    if not user:
        c.rollback(); flash("Không tìm thấy thành viên.","error")
    elif user["balance"]+delta<0:
        c.rollback(); flash("Không thể trừ tiền vì số dư không đủ.","error")
    else:
        now=datetime.utcnow().isoformat(); c.execute("UPDATE users SET balance=balance+? WHERE id=?",(delta,uid))
        c.execute("INSERT INTO ledger(user_id,amount,kind,memo,created_at) VALUES(?,?,?,?,?)",(uid,delta,"admin_credit" if delta>0 else "admin_debit",("Admin cộng tiền: " if delta>0 else "Admin trừ tiền: ")+memo,now))
        c.commit(); flash(("Đã cộng " if delta>0 else "Đã trừ ")+f"{amount:,.0f}đ cho {user['username']}.","success")
    return redirect(url_for("admin")+"#members-panel")

@app.route("/admin/refund/<int:rid>/<action>",methods=["POST"])
@login_required
@admin_required
def admin_refund(rid,action):
    if action not in ("approve","reject"): return "Bad request",400
    c=conn(); c.execute("BEGIN IMMEDIATE")
    r=c.execute("SELECT * FROM refund_requests WHERE id=?",(rid,)).fetchone()
    if not r or r["status"]!="pending":
        c.rollback(); flash("Yêu cầu hoàn tiền đã được xử lý hoặc không tồn tại.","error")
        return redirect(url_for("admin")+"#refunds-panel")
    now=datetime.utcnow().isoformat(); note=request.form.get("admin_note","").strip()[:500]
    if action=="approve":
        order=c.execute("SELECT status FROM orders WHERE id=?",(r["order_id"],)).fetchone()
        if not order or order["status"]!="approved":
            c.rollback(); flash("Đơn không còn đủ điều kiện hoàn tiền.","error")
            return redirect(url_for("admin")+"#refunds-panel")
        c.execute("UPDATE users SET balance=balance+? WHERE id=?",(r["amount"],r["user_id"]))
        c.execute("INSERT INTO ledger(user_id,amount,kind,memo,created_at) VALUES(?,?,?,?,?)",(r["user_id"],r["amount"],"refund",f"Hoàn tiền yêu cầu #{rid} cho đơn #{r['order_id']}",now))
        c.execute("UPDATE orders SET status='refunded',note=?,updated_at=? WHERE id=?",(("Đã hoàn tiền. "+note)[:500],now,r["order_id"]))
        c.execute("UPDATE refund_requests SET status='approved',admin_note=?,reviewed_at=? WHERE id=?",(note,now,rid)); msg="Đã duyệt hoàn tiền và cộng lại số dư."
    else:
        c.execute("UPDATE refund_requests SET status='rejected',admin_note=?,reviewed_at=? WHERE id=?",(note,now,rid)); msg="Đã từ chối yêu cầu; số dư không thay đổi."
    c.commit(); flash(msg,"success"); return redirect(url_for("admin")+"#refunds-panel")

@app.route("/admin/service",methods=["POST"])
@login_required
@admin_required
def add_service():
    key=request.form.get("platform"); name=request.form.get("name","").strip()
    price=request.form.get("price",type=int); cost=request.form.get("cost_price",type=int) or 0; mn=request.form.get("min_qty",type=int); mx=request.form.get("max_qty",type=int)
    code=request.form.get("provider_service_code", "").strip()[:100]; category=request.form.get("category", "general").strip()[:60]
    if key not in PLATFORMS or not name or price is None or mn is None or mx is None or mn<1 or mx<mn:
        flash("Dữ liệu dịch vụ không hợp lệ.", "error")
    else:
        conn().execute("INSERT INTO services(platform,name,description,price,min_qty,max_qty,cost_price,provider_service_code,category) VALUES(?,?,?,?,?,?,?,?,?)",
                       (key,name,request.form.get("description","")[:300],price,mn,mx,cost,code,category))
        conn().commit(); flash("Đã thêm dịch vụ.", "success")
    return redirect(url_for("admin"))

@app.route("/admin/service/<int:sid>/update",methods=["POST"])
@login_required
@admin_required
def update_service(sid):
    name=request.form.get("name","").strip()[:120]
    price=request.form.get("price",type=int); cost=request.form.get("cost_price",type=int) or 0
    mn=request.form.get("min_qty",type=int); mx=request.form.get("max_qty",type=int)
    code=request.form.get("provider_service_code","").strip()[:100]
    if not name or price is None or price<0 or cost<0 or mn is None or mx is None or mn<1 or mx<mn:
        flash("Thông tin cập nhật dịch vụ không hợp lệ.", "error")
    else:
        c=conn(); c.execute("UPDATE services SET name=?,price=?,cost_price=?,min_qty=?,max_qty=?,provider_service_code=? WHERE id=?",(name,price,cost,mn,mx,code,sid)); c.commit()
        flash("Đã cập nhật giá bán, giá vốn, giới hạn và mã dịch vụ.", "success")
    return redirect(url_for("admin")+"#members-panel")

@app.route("/admin/service-server",methods=["POST"])
@login_required
@admin_required
def add_service_server():
    sid=request.form.get("service_id",type=int); pid=request.form.get("provider_id",type=int)
    code=request.form.get("server_code","").strip()[:80]; title=request.form.get("title","").strip()[:120]
    cost=request.form.get("cost_price",type=int); sale=request.form.get("sale_price",type=int)
    mn=request.form.get("min_qty",type=int); mx=request.form.get("max_qty",type=int)
    service=conn().execute("SELECT id FROM services WHERE id=?",(sid,)).fetchone() if sid else None
    if not service or not code or not title or cost is None or sale is None or cost<0 or sale<0 or mn is None or mx is None or mn<1 or mx<mn:
        flash("Thông tin máy chủ / bảng giá không hợp lệ.","error")
    else:
        now=datetime.utcnow().isoformat()
        conn().execute("INSERT INTO service_servers(service_id,provider_id,server_code,title,description,cost_price,sale_price,min_qty,max_qty,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(sid,pid or None,code,title,request.form.get("description","")[:300],cost,sale,mn,mx,now,now))
        conn().commit(); flash("Đã thêm máy chủ và bảng giá cho dịch vụ.","success")
    return redirect(url_for("admin")+"#apis-panel")

@app.route("/admin/service-server/<int:server_id>/update",methods=["POST"])
@login_required
@admin_required
def update_service_server(server_id):
    code=request.form.get("server_code","").strip()[:80]; title=request.form.get("title","").strip()[:120]
    cost=request.form.get("cost_price",type=int); sale=request.form.get("sale_price",type=int)
    mn=request.form.get("min_qty",type=int); mx=request.form.get("max_qty",type=int)
    if not code or not title or cost is None or sale is None or cost<0 or sale<0 or mn is None or mx is None or mn<1 or mx<mn:
        flash("Bảng giá máy chủ không hợp lệ.","error")
    else:
        c=conn(); c.execute("UPDATE service_servers SET server_code=?,title=?,cost_price=?,sale_price=?,min_qty=?,max_qty=?,updated_at=? WHERE id=?",(code,title,cost,sale,mn,mx,datetime.utcnow().isoformat(),server_id)); c.commit()
        flash("Đã cập nhật bảng giá máy chủ.","success")
    return redirect(url_for("admin")+"#apis-panel")

@app.route("/admin/service-server/<int:server_id>/toggle",methods=["POST"])
@login_required
@admin_required
def toggle_service_server(server_id):
    c=conn(); c.execute("UPDATE service_servers SET active=1-active,updated_at=? WHERE id=?",(datetime.utcnow().isoformat(),server_id)); c.commit()
    flash("Đã đổi trạng thái máy chủ.","success"); return redirect(url_for("admin")+"#apis-panel")

@app.route("/admin/service/<int:sid>/toggle",methods=["POST"])
@login_required
@admin_required
def toggle_service(sid):
    c=conn(); c.execute("UPDATE services SET active=1-active WHERE id=?",(sid,)); c.commit()
    flash("Đã đổi trạng thái dịch vụ.", "success"); return redirect(url_for("admin"))

def hourly_backup_worker():
    """Check once a minute while the process is awake; snapshot once per UTC hour."""
    while True:
        try:
            run_hourly_backup_if_due()
            run_daily_full_site_backup_if_due()
        except Exception:
            app.logger.exception("Hourly backup worker error")
        time.sleep(60)


# Initialize the database when imported by Gunicorn as well as when run directly.
init_db()
threading.Thread(target=hourly_backup_worker, name="onsocial-hourly-backup", daemon=True).start()

if __name__=="__main__":
    app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)),debug=False)
