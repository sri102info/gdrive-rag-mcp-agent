# Google Drive Agentic RAG & Custom MCP Server

An Agentic RAG assistant that connects LLMs to Google Drive and a local ChromaDB vector store via a custom **Model Context Protocol (MCP)** server, backed by a two-tier `pytest` evaluation harness.

## Architecture

```text
+----------------------------+       MCP (stdio)       +-----------------------------+
|  src/agent_mcp_client.py   | <=====================> |   src/drive_mcp_server.py   |
|  (Gemini + Tool Loop)      |   discover & call tools |   (FastMCP Server)          |
+----------------------------+                         +--------------+--------------+
                                                                      |
                                               +----------------------+----------------------+
                                               v                                             v
                                 +---------------------------+                 +---------------------------+
                                 |   ChromaDB (Vector Store) |                 |  Google Drive REST API v3 |
                                 |   all-MiniLM-L6-v2 (384d) |                 |  Service Account (RO)     |
                                 +---------------------------+                 +---------------------------+
```

## Project Structure

```text
gdrive-rag-mcp-agent/
├── src/
│   ├── gdrive_helper.py          # Google Drive REST API v3 client & text extractors
│   ├── ingest_drive.py           # Google Drive -> ChromaDB indexer
│   ├── drive_mcp_server.py       # Custom FastMCP Server (tools & resources)
│   └── agent_mcp_client.py       # Gemini MCP Client & eval runner
├── scripts/
│   ├── inspect_db.py             # Inspect ChromaDB chunks, metadata & embeddings
│   └── prototypes/               # Earlier v1 / v1.5 standalone versions
├── tests/
│   ├── test_mcp_and_rag.py       # Tier 1: Deterministic MCP, RAG & security tests
│   ├── test_client_guards.py     # Tier 1: Tool-loop cap & empty-response guards
│   └── test_agent_e2e.py         # Tier 2: Live LLM trajectory & hallucination evals
│   └── test_sync_and_filters.py  # Tier 2: Test Sync and Filters
├── pytest.ini
├── requirements.txt
└── .env.example
```

## Key Engineering Highlights
- **Decoupled MCP Architecture:** Exposes tools (`list_files`, `search_docs`, `read_full_file`) and resource (`drive://status`) behind a standard `FastMCP` server over `stdio`, making it compatible with any MCP client (custom Gemini client, Claude Desktop, Cursor).
- **Reliable Indexing & Metadata-Filtered RAG:** Supports `.md`, `.txt`, `.pdf`, `.docx`, `.sh`, `.py`, Google Docs, and Google Sheets (`all-MiniLM-L6-v2` in ChromaDB). Automatically prunes stale or deleted chunks on re-index and enforces consistent, case-insensitive folder and subfolder filtering across both `list_files` and `search_docs` with clickable Drive citations.
- **Least-Privilege Security:** Authenticates via a Google Cloud Service Account using `drive.readonly` scope restricted to a single shared folder, combined with reads restricted to an exact-path allowlist from the Drive listing.
- **Bounded & Resilient Execution:** Caps agent tool-calling loops (`MAX_TOOL_ROUNDS = 6`) to prevent runaway iterations, safely handles empty or safety-blocked LLM responses, and uses `requests`-backed `AuthorizedSession` with strict HTTP timeouts plus a 60s TTL in-memory Drive file tree cache.
- **Multi-Tier `pytest` Evaluation Suite:**
  - **Offline Unit & Guard Tests (`test_sync_and_filters.py`, `test_client_guards.py`):** Run with zero credentials or API calls using `chromadb.EphemeralClient()` and mock sessions to verify stale-chunk pruning, failure-safe re-indexing, subfolder `$in` filtering, bounded tool-loop recovery, and blocked-response handling.
  - **Drive & RAG Integration Tests (`test_mcp_and_rag.py`):** Validate live MCP `stdio` server contracts, ChromaDB retrieval recall, folder isolation, and Drive reads (requires `credentials.json` and indexed `chroma_db/`).
  - **Live LLM E2E Evals (`test_agent_e2e.py`):** Validate Gemini tool-routing trajectories, source citation enforcement, and zero-hallucination refusal on out-of-scope queries.

## Quickstart

```bash
# 1. Create Python 3.12 virtual environment
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -r requirements.txt

# 2. Configure Google Drive Service Account
# - Enable Google Drive API in Google Cloud Console
# - Download Service Account JSON key as credentials.json in the project root
# - Share a Drive folder (Viewer access) with the service account email

# 3. Configure environment variables
cp .env.example .env
# Edit .env and set GEMINI_API_KEY and GOOGLE_DRIVE_FOLDER_ID

# 4. Index Drive documents into ChromaDB & start the MCP agent
python -m src.ingest_drive
python -m src.agent_mcp_client
```

## Inspect MCP Tools Standalone

```bash
fastmcp list src/drive_mcp_server.py
```

## Running the Evaluation Suite

```bash
# Tier 1: Fast deterministic MCP, RAG & security checks (no LLM quota used)
pytest -m "not e2e" -v

# Tier 2: Live LLM trajectory & hallucination evals
pytest -m e2e -v

# Full suite
pytest -v
```