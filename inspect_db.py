import chromadb

client = chromadb.PersistentClient(path="./chroma_db")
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