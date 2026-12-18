import chromadb
from src.ingest_drive import sync_index


def _get_ephemeral_collection(name: str):
    client = chromadb.EphemeralClient()
    # Delete first if a previous test in the same process used the same name
    try:
        client.delete_collection(name)
    except Exception:
        pass
    return client.create_collection(name)


def test_sync_index_prunes_shrunk_and_deleted_files():
    collection = _get_ephemeral_collection("test_prune")

    initial_files = [
        {"id": "f1", "folder": "HR", "filepath": "HR/policy.md", "webViewLink": "https://example/f1"},
        {"id": "f2", "folder": "HR", "filepath": "HR/old.md", "webViewLink": "https://example/f2"},
    ]
    contents = {
        "f1": "A" * 1200,  # 3 chunks (chunk_size=500, overlap=50)
        "f2": "Old deleted content " * 30,
    }

    sync_index(collection, initial_files, lambda f: contents[f["id"]])
    f1_before = collection.get(where={"file_id": "f1"})
    f2_before = collection.get(where={"file_id": "f2"})
    assert len(f1_before["ids"]) == 3
    assert len(f2_before["ids"]) >= 1

    # Now f1 shrinks to 1 chunk, and f2 is deleted from Drive
    updated_files = [initial_files[0]]
    contents["f1"] = "Short updated policy."
    stats = sync_index(collection, updated_files, lambda f: contents[f["id"]])

    f1_after = collection.get(where={"file_id": "f1"})
    f2_after = collection.get(where={"file_id": "f2"})
    assert len(f1_after["ids"]) == 1
    assert f1_after["documents"] == ["Short updated policy."]
    assert f2_after["ids"] == []
    assert stats["stale_files_removed"] == 1


def test_sync_index_preserves_existing_chunks_if_read_fails():
    collection = _get_ephemeral_collection("test_fail_safe")
    files = [{"id": "f1", "folder": "HR", "filepath": "HR/policy.md", "webViewLink": ""}]

    sync_index(collection, files, lambda _: "Keep this content safe.")

    def failing_read(_):
        raise RuntimeError("Simulated Drive timeout")

    stats = sync_index(collection, files, failing_read)
    saved = collection.get(where={"file_id": "f1"})
    assert stats["files_indexed"] == 0
    assert saved["documents"] == ["Keep this content safe."]


def test_subfolder_parent_in_filter_works_with_many_sibling_docs():
    collection = _get_ephemeral_collection("test_subfolders")

    files = [
        {"id": f"hr_{i}", "folder": "HR", "filepath": f"HR/doc_{i}.md", "webViewLink": ""}
        for i in range(15)
    ]
    files.append(
        {"id": "sub_1", "folder": "HR", "filepath": "HR/Policies/travel.md", "webViewLink": ""}
    )

    def read_fn(f):
        if f["id"] == "sub_1":
            return "International travel reimbursement policy requires receipts."
        return "General HR handbook reimbursement and travel overview."

    sync_index(collection, files, read_fn)

    # Pre-ranking parent=$in filter finds the subfolder doc even though 15 HR docs exist
    res = collection.query(
        query_texts=["travel reimbursement"],
        n_results=3,
        where={"parent": {"$in": ["hr/policies"]}},
    )
    assert res["metadatas"][0][0]["filepath"] == "HR/Policies/travel.md"