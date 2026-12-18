import chromadb
import os
from gdrive_helper import get_drive_service, list_drive_files, read_drive_file_text

ROOT_FOLDER_ID = os.environ["GOOGLE_DRIVE_FOLDER_ID"]
DB_DIR = "./chroma_db"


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

    docs, metadatas, ids = [], [], []

    for f in files:
        try:
            content = read_drive_file_text(service, f).strip()
        except Exception as e:
            print(f"Skipping {f['filepath']}: {e}")
            continue

        if not content:
            continue

        for idx, chunk in enumerate(chunk_text(content)):
            docs.append(chunk)
            metadatas.append({
                "folder": f["folder"],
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