import os
import chromadb
from utils import extract_text, SUPPORTED_EXTENSIONS

DATA_DIR = "./drive_data"
DB_DIR = "./chroma_db"

def chunk_text(text: str, chunk_size: int = 500, overlap: int = 50) -> list[str]:
    chunks = []
    start = 0
    while start < len(text):
        chunks.append(text[start : start + chunk_size])
        start += chunk_size - overlap
    return chunks

def main():
    if not os.path.exists(DATA_DIR):
        print(f"Error: Folder '{os.path.abspath(DATA_DIR)}' does not exist.")
        return

    client = chromadb.PersistentClient(path=DB_DIR)
    collection = client.get_or_create_collection(name="internal_drive")

    docs, metadatas, ids = [], [], []

    for root, _, files in os.walk(DATA_DIR):
        for filename in files:
            if not filename.lower().endswith(SUPPORTED_EXTENSIONS):
                continue

            full_path = os.path.join(root, filename)
            rel_path = os.path.relpath(full_path, DATA_DIR).replace("\\", "/")
            folder = rel_path.split("/")[0] if "/" in rel_path else "root"

            try:
                content = extract_text(full_path).strip()
            except Exception as e:
                print(f"Skipping {rel_path}: {e}")
                continue

            if not content:
                continue

            for idx, chunk in enumerate(chunk_text(content)):
                docs.append(chunk)
                metadatas.append({"folder": folder, "filepath": rel_path})
                ids.append(f"{rel_path}#chunk_{idx}")

    if docs:
        collection.upsert(documents=docs, metadatas=metadatas, ids=ids)
        print(f"Indexed {len(docs)} chunks from {DATA_DIR} into {DB_DIR}.")
    else:
        print("No supported files found.")

if __name__ == "__main__":
    main()