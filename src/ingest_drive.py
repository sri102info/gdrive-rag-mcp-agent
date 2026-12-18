import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
from dotenv import load_dotenv
load_dotenv(os.path.join(ROOT_DIR, ".env"))
import chromadb
from src import gdrive_helper
from src.gdrive_helper import get_drive_service, list_drive_files, read_drive_file_text

gdrive_helper.CREDENTIALS_FILE = os.path.join(ROOT_DIR, "credentials.json")
ROOT_FOLDER_ID = os.environ.get("GOOGLE_DRIVE_FOLDER_ID", "")
DB_DIR = os.path.join(ROOT_DIR, "chroma_db")


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 50) -> list[str]:
    chunks = []
    start = 0
    while start < len(text):
        chunks.append(text[start : start + chunk_size])
        start += chunk_size - overlap
    return chunks


def main():
    service = get_drive_service()
    files = list_drive_files(service, ROOT_FOLDER_ID)
    print(f"Found {len(files)} files in Google Drive.")

    client = chromadb.PersistentClient(path=DB_DIR)
    collection = client.get_or_create_collection(name="google_drive")

    # Track which file_ids currently exist in ChromaDB so we can prune deleted files
    existing = collection.get(include=["metadatas"])
    existing_file_ids = {
        m["file_id"] for m in (existing.get("metadatas") or []) if m and "file_id" in m
    }
    current_file_ids = {f["id"] for f in files}

    # 1. Remove chunks for files deleted or moved out of the Drive folder
    for stale_id in existing_file_ids - current_file_ids:
        collection.delete(where={"file_id": stale_id})
        print(f"Removed stale chunks for deleted file_id={stale_id}")

    docs, metadatas, ids = [], [], []

    for f in files:
        try:
            content = read_drive_file_text(service, f).strip()
        except Exception as e:
            print(f"Skipping {f['filepath']}: {e}")
            continue

        # 2. Remove old chunks for this file before re-upserting (handles shrunk files)
        if f["id"] in existing_file_ids:
            collection.delete(where={"file_id": f["id"]})

        if not content:
            continue

        for idx, chunk in enumerate(chunk_text(content)):
            docs.append(chunk)
            metadatas.append({
                "folder": f["folder"].lower(),
                "filepath": f["filepath"],
                "file_id": f["id"],
                "url": f["webViewLink"],
            })
            ids.append(f"{f['id']}#chunk_{idx}")

    if docs:
        collection.upsert(documents=docs, metadatas=metadatas, ids=ids)
        print(f"Indexed {len(docs)} chunks from Google Drive into {DB_DIR}.")
    else:
        print("No supported content found to index.")


if __name__ == "__main__":
    main()