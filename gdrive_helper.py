import io
import os
import socket
from pypdf import PdfReader
from docx import Document
from google.oauth2 import service_account
from google.auth.transport.requests import AuthorizedSession

# Prefer IPv4 so macOS Wi-Fi IPv6 blackholes never stall connections
_orig_getaddrinfo = socket.getaddrinfo
def _prefer_ipv4(host, port, family=0, type=0, proto=0, flags=0):
    res = _orig_getaddrinfo(host, port, family, type, proto, flags)
    ipv4 = [r for r in res if r[0] == socket.AF_INET]
    return ipv4 or res
socket.getaddrinfo = _prefer_ipv4

SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]
CREDENTIALS_FILE = "credentials.json"
DRIVE_API = "https://www.googleapis.com/drive/v3/files"

TEXT_EXTENSIONS = (".md", ".txt", ".sh", ".py", ".sql", ".json", ".yaml", ".yml", ".csv", ".log")
GOOGLE_DOC_MIME = "application/vnd.google-apps.document"
GOOGLE_SHEET_MIME = "application/vnd.google-apps.spreadsheet"
FOLDER_MIME = "application/vnd.google-apps.folder"


def get_drive_service():
    creds = service_account.Credentials.from_service_account_file(
        CREDENTIALS_FILE, scopes=SCOPES
    )
    return AuthorizedSession(creds)


def list_drive_files(service, root_folder_id: str, prefix: str = "") -> list[dict]:
    """Recursively lists all files inside the shared Google Drive folder."""
    results = []
    page_token = None

    while True:
        params = {
            "q": f"'{root_folder_id}' in parents and trashed = false",
            "fields": "nextPageToken, files(id, name, mimeType, webViewLink)",
        }
        if page_token:
            params["pageToken"] = page_token

        resp = service.get(DRIVE_API, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()

        for item in data.get("files", []):
            name = item["name"]
            mime = item["mimeType"]
            rel_path = f"{prefix}/{name}" if prefix else name

            if mime == FOLDER_MIME:
                results.extend(list_drive_files(service, item["id"], prefix=rel_path))
            else:
                folder = rel_path.split("/")[0] if "/" in rel_path else "root"
                results.append({
                    "id": item["id"],
                    "name": name,
                    "folder": folder,
                    "filepath": rel_path,
                    "mimeType": mime,
                    "webViewLink": item.get("webViewLink") or f"https://drive.google.com/file/d/{item['id']}/view",
                })

        page_token = data.get("nextPageToken")
        if not page_token:
            break

    return results


def read_drive_file_text(service, file_info: dict) -> str:
    """Downloads or exports a Google Drive file and extracts plain text."""
    file_id = file_info["id"]
    mime = file_info["mimeType"]
    ext = os.path.splitext(file_info["name"])[1].lower()

    if mime == GOOGLE_DOC_MIME:
        resp = service.get(f"{DRIVE_API}/{file_id}/export", params={"mimeType": "text/plain"}, timeout=30)
        resp.raise_for_status()
        return resp.content.decode("utf-8", errors="replace")

    if mime == GOOGLE_SHEET_MIME:
        resp = service.get(f"{DRIVE_API}/{file_id}/export", params={"mimeType": "text/csv"}, timeout=30)
        resp.raise_for_status()
        return resp.content.decode("utf-8", errors="replace")

    if ext in TEXT_EXTENSIONS:
        resp = service.get(f"{DRIVE_API}/{file_id}", params={"alt": "media"}, timeout=30)
        resp.raise_for_status()
        return resp.content.decode("utf-8", errors="replace")

    if ext == ".pdf":
        resp = service.get(f"{DRIVE_API}/{file_id}", params={"alt": "media"}, timeout=30)
        resp.raise_for_status()
        reader = PdfReader(io.BytesIO(resp.content))
        return "\n".join(page.extract_text() or "" for page in reader.pages)

    if ext == ".docx":
        resp = service.get(f"{DRIVE_API}/{file_id}", params={"alt": "media"}, timeout=30)
        resp.raise_for_status()
        doc = Document(io.BytesIO(resp.content))
        return "\n".join(p.text for p in doc.paragraphs)

    raise ValueError(f"Unsupported file type: {file_info['name']} ({mime})")