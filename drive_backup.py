"""Google Drive off-site backup helpers using a Google service account."""
import base64, json, os, time, urllib.parse, urllib.request, urllib.error
from datetime import datetime, timedelta

_TOKEN_CACHE = {"token": None, "expires": 0}

class DriveBackupError(RuntimeError):
    pass

def _b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

def _credentials():
    raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    if not raw:
        raise DriveBackupError("Chưa cấu hình GOOGLE_SERVICE_ACCOUNT_JSON trên Render.")
    try:
        info = json.loads(raw)
        if not info.get("client_email") or not info.get("private_key"):
            raise ValueError("Thiếu client_email/private_key")
        return info
    except Exception as exc:
        raise DriveBackupError("GOOGLE_SERVICE_ACCOUNT_JSON không hợp lệ: " + str(exc))

def _access_token():
    if _TOKEN_CACHE["token"] and _TOKEN_CACHE["expires"] > time.time() + 60:
        return _TOKEN_CACHE["token"]
    info = _credentials()
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    now = int(time.time())
    header = _b64url(json.dumps({"alg":"RS256","typ":"JWT"}, separators=(",", ":")).encode())
    claims = _b64url(json.dumps({
        "iss": info["client_email"],
        "scope": "https://www.googleapis.com/auth/drive",
        "aud": info.get("token_uri", "https://oauth2.googleapis.com/token"),
        "iat": now, "exp": now + 3600
    }, separators=(",", ":")).encode())
    unsigned = (header + "." + claims).encode()
    key = serialization.load_pem_private_key(info["private_key"].encode(), password=None)
    signature = key.sign(unsigned, padding.PKCS1v15(), hashes.SHA256())
    assertion = unsigned.decode() + "." + _b64url(signature)
    body = urllib.parse.urlencode({
        "grant_type":"urn:ietf:params:oauth:grant-type:jwt-bearer",
        "assertion":assertion
    }).encode()
    req = urllib.request.Request(info.get("token_uri", "https://oauth2.googleapis.com/token"), data=body,
                                 headers={"Content-Type":"application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=25) as response:
            payload = json.loads(response.read().decode())
    except Exception as exc:
        raise DriveBackupError("Không lấy được quyền truy cập Google Drive: " + str(exc))
    _TOKEN_CACHE["token"] = payload["access_token"]
    _TOKEN_CACHE["expires"] = time.time() + int(payload.get("expires_in", 3600))
    return _TOKEN_CACHE["token"]

def _api(url, method="GET", data=None, headers=None):
    h = {"Authorization": "Bearer " + _access_token()}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=90) as response:
            raw = response.read()
            return json.loads(raw.decode()) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:1200]
        raise DriveBackupError("Google Drive API trả lỗi " + str(exc.code) + ": " + detail)
    except Exception as exc:
        raise DriveBackupError("Không kết nối được Google Drive: " + str(exc))

def drive_is_configured():
    return bool(os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip() and
                os.environ.get("GOOGLE_DRIVE_FOLDER_ID", "").strip())

def drive_service_email():
    try:
        return _credentials().get("client_email", "")
    except Exception:
        return ""

def upload_backup(path):
    if not drive_is_configured():
        raise DriveBackupError("Thiếu GOOGLE_SERVICE_ACCOUNT_JSON hoặc GOOGLE_DRIVE_FOLDER_ID.")
    folder = os.environ["GOOGLE_DRIVE_FOLDER_ID"].strip()
    filename = os.path.basename(path)
    boundary = "onsocial_" + str(int(time.time() * 1000))
    mime_type = "application/zip" if filename.lower().endswith(".zip") else "application/vnd.sqlite3"
    metadata = json.dumps({"name": filename, "parents": [folder], "mimeType": mime_type}).encode()
    with open(path, "rb") as stream:
        content = stream.read()
    body = (b"--" + boundary.encode() + b"\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n" + metadata +
            b"\r\n--" + boundary.encode() + b"\r\nContent-Type: " + mime_type.encode() + b"\r\n\r\n" + content +
            b"\r\n--" + boundary.encode() + b"--")
    url = "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&supportsAllDrives=true&fields=id,name,createdTime,size,webViewLink"
    result = _api(url, method="POST", data=body, headers={"Content-Type": "multipart/related; boundary=" + boundary})
    return result

def list_backups(limit=20):
    if not drive_is_configured():
        return []
    folder = os.environ["GOOGLE_DRIVE_FOLDER_ID"].strip()
    query = "'" + folder.replace("'", "\\'") + "' in parents and trashed=false"
    params = urllib.parse.urlencode({"q":query,"orderBy":"createdTime desc","pageSize":min(max(int(limit),1),100),
                                     "fields":"files(id,name,createdTime,size,webViewLink)","includeItemsFromAllDrives":"true","supportsAllDrives":"true"})
    return _api("https://www.googleapis.com/drive/v3/files?" + params).get("files", [])

def download_backup(file_id):
    if not drive_is_configured() or not file_id or len(file_id) > 200:
        raise DriveBackupError("Yêu cầu tải bản sao lưu không hợp lệ.")
    url = "https://www.googleapis.com/drive/v3/files/" + urllib.parse.quote(file_id, safe="") + "?alt=media&supportsAllDrives=true"
    req = urllib.request.Request(url, headers={"Authorization":"Bearer " + _access_token()})
    try:
        with urllib.request.urlopen(req, timeout=90) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        raise DriveBackupError("Không tải được file từ Drive (HTTP " + str(exc.code) + ").")
