import os
import posixpath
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
DB_DIR = os.path.join(ROOT_DIR, "chroma_db")


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 50) -> list[str]:
    chunks = []
    start = 0
    while start < len(text):
        chunks.append(text[start : start + chunk_size])
        start += chunk_size - overlap
    return chunks


def sync_index(collection, files: list[dict], read_fn) -> dict:
    """Syncs Drive files into a Chroma collection safely, one file at a time."""
    existing = collection.get(include=["metadatas"])
    existing_file_ids = {
        m["file_id"] for m in (existing.get("metadatas") or []) if m and "file_id" in m
    }
    current_file_ids = {f["id"] for f in files}

    stale_removed = 0
    for stale_id in existing_file_ids - current_file_ids:
        collection.delete(where={"file_id": stale_id})
        stale_removed += 1

    files_indexed = 0
    chunks_indexed = 0

    for f in files:
        try:
            content = read_fn(f).strip()
        except Exception as e:
            print(f"Skipping {f['filepath']}: {e}")
            continue

        # Delete and upsert per file so a partial failure never wipes already-indexed files
        if f["id"] in existing_file_ids:
            collection.delete(where={"file_id": f["id"]})

        if not content:
            continue

        parent = posixpath.dirname(f["filepath"]).lower()
        chunks = chunk_text(content)
        docs = chunks
        metadatas = [
            {
                "folder": f["folder"].lower(),
                "parent": parent,
                "filepath": f["filepath"],
                "file_id": f["id"],
                "url": f.get("webViewLink", ""),
            }
            for _ in chunks
        ]
        ids = [f"{f['id']}#chunk_{idx}" for idx in range(len(chunks))]

        collection.upsert(documents=docs, metadatas=metadatas, ids=ids)
        files_indexed += 1
        chunks_indexed += len(chunks)

    return {
        "files_indexed": files_indexed,
        "chunks_indexed": chunks_indexed,
        "stale_files_removed": stale_removed,
    }


def main():
    root_folder_id = os.environ["GOOGLE_DRIVE_FOLDER_ID"]
    service = get_drive_service()
    files = list_drive_files(service, root_folder_id)
    print(f"Found {len(files)} files in Google Drive.")

    client = chromadb.PersistentClient(path=DB_DIR)
    collection = client.get_or_create_collection(name="google_drive")

    stats = sync_index(collection, files, lambda f: read_drive_file_text(service, f))
    print(
        f"Indexed {stats['chunks_indexed']} chunks across {stats['files_indexed']} files "
        f"(removed {stats['stale_files_removed']} stale files)."
    )


if __name__ == "__main__":
    main()