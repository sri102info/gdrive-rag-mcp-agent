import os
import sys
import chromadb

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_DIR = os.path.join(ROOT_DIR, "chroma_db")
COLLECTION_NAME = sys.argv[1] if len(sys.argv) > 1 else "google_drive"

client = chromadb.PersistentClient(path=DB_DIR)
available = [c.name for c in client.list_collections()]

if COLLECTION_NAME not in available:
    print(f"Collection '{COLLECTION_NAME}' not found. Available collections: {available}")
    sys.exit(1)

collection = client.get_collection(COLLECTION_NAME)
print(f"Collection: {COLLECTION_NAME} | Total chunks stored: {collection.count()}\n")

data = collection.get(include=["documents", "metadatas", "embeddings"])
for chunk_id, meta, doc, emb in zip(
    data["ids"], data["metadatas"], data["documents"], data["embeddings"]
):
    print(f"ID: {chunk_id}")
    print(f"Metadata: {meta}")
    print(f"Vector (first 5 of {len(emb)} dims): {[round(x, 4) for x in emb[:5]]}")
    print(f"Text:\n{doc}")
    print("-" * 60)