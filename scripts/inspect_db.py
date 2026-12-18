import chromadb
import os

DB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "chroma_db")

client = chromadb.PersistentClient(path=DB_DIR)
collection = client.get_collection("internal_drive")

print(f"Total chunks stored: {collection.count()}\n")
data = collection.get(include=["documents", "metadatas", "embeddings"])

for chunk_id, meta, doc, emb in zip(
    data["ids"], data["metadatas"], data["documents"], data["embeddings"]
):
    print(f"ID: {chunk_id}")
    print(f"Metadata: {meta}")
    print(f"Vector (first 5 of {len(emb)} dims): {[round(x, 4) for x in emb[:5]]}")
    print(f"Text:\n{doc}")
    print("-" * 60)