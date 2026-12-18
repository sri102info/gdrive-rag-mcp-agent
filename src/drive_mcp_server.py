import os
import sys
from dotenv import load_dotenv


ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
load_dotenv(os.path.join(ROOT_DIR, ".env"))

import time
import chromadb
from fastmcp import FastMCP
from src import gdrive_helper
from src.gdrive_helper import get_drive_service, list_drive_files, read_drive_file_text

gdrive_helper.CREDENTIALS_FILE = os.path.join(ROOT_DIR, "credentials.json")
DB_DIR = os.path.join(ROOT_DIR, "chroma_db")

ROOT_FOLDER_ID = os.environ.get("GOOGLE_DRIVE_FOLDER_ID", "")
_FILES_CACHE = {"data": None, "expires_at": 0.0}

def get_cached_files() -> list[dict]:
    now = time.time()
    if _FILES_CACHE["data"] is None or now > _FILES_CACHE["expires_at"]:
        t0 = time.perf_counter()
        _FILES_CACHE["data"] = list_drive_files(drive_service, ROOT_FOLDER_ID)
        _FILES_CACHE["expires_at"] = now + 60
        print(f"[MCP Server] Refreshed Drive file list in {time.perf_counter() - t0:.2f}s", file=sys.stderr)
    return _FILES_CACHE["data"]

# Initialize MCP Server, Google Drive client, and ChromaDB at module level
mcp = FastMCP("CompanyDriveRAG")
drive_service = get_drive_service()
chroma_client = chromadb.PersistentClient(path=DB_DIR)
collection = chroma_client.get_or_create_collection(name="google_drive")


# --- MCP Tool 1: Browse Drive ---
@mcp.tool()
def list_files(folder: str = "") -> str:
    """Lists all files in Google Drive, optionally filtered by folder name (e.g., 'HR' or 'Engineering')."""
    print(f"[MCP Server] list_files(folder='{folder}')", file=sys.stderr)
    # files = list_drive_files(drive_service, ROOT_FOLDER_ID)
    files = get_cached_files()
    matched = [
        f"{f['filepath']} (URL: {f['webViewLink']})"
        for f in files
        if not folder or f["filepath"].lower().startswith(folder.lower() + "/")
    ]
    return "\n".join(matched) if matched else "No matching files found."


# --- MCP Tool 2: RAG Search over ChromaDB ---
@mcp.tool()
def search_docs(query: str, folder: str = "") -> str:
    """Searches indexed Google Drive chunks by semantic meaning. Optionally filter by folder or subfolder path."""
    print(f"[MCP Server] search_docs(query='{query}', folder='{folder}')", file=sys.stderr)
    norm_folder = folder.strip("/").lower()

    if norm_folder:
        top_folder = norm_folder.split("/")[0]
        where_filter = {"folder": top_folder}
        # Fetch extra candidates if a nested subfolder path was given so post-filtering still yields top 3
        n_results = 10 if "/" in norm_folder else 3
    else:
        where_filter = None
        n_results = 3

    results = collection.query(query_texts=[query], n_results=n_results, where=where_filter)

    docs = results.get("documents", [[]])[0]
    metas = results.get("metadatas", [[]])[0]

    # If a nested path like "HR/Policies" was passed, filter by exact path prefix
    if "/" in norm_folder:
        filtered = [
            (d, m) for d, m in zip(docs, metas)
            if m["filepath"].lower().startswith(norm_folder + "/")
        ][:3]
    else:
        filtered = list(zip(docs, metas))

    if not filtered:
        return "No relevant snippets found."

    formatted = [
        f"[Source: {meta['filepath']} | {meta.get('url', '')}]\n{doc}"
        for doc, meta in filtered
    ]
    return "\n---\n".join(formatted)


# --- MCP Tool 3: Read Entire File Live ---
@mcp.tool()
def read_full_file(filepath: str) -> str:
    """Reads the complete content of a specific file from Google Drive (e.g., 'PDFs/resume.pdf')."""
    print(f"[MCP Server] read_full_file(filepath='{filepath}')", file=sys.stderr)
    # files = list_drive_files(drive_service, ROOT_FOLDER_ID)
    files = get_cached_files()
    match = next((f for f in files if f["filepath"].lower() == filepath.lower()), None)
    if not match:
        return f"Error: File '{filepath}' not found in Google Drive."
    try:
        return read_drive_file_text(drive_service, match)
    except Exception as e:
        return f"Error reading '{filepath}': {e}"


# --- Bonus: MCP Resource (Read-only context clients can inspect directly) ---
@mcp.resource("drive://status")
def drive_status() -> str:
    """Returns index stats for the Google Drive vector database."""
    return f"Indexed chunks in ChromaDB: {collection.count()}"


if __name__ == "__main__":
    mcp.run()  # Runs over stdio by default