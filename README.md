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
│   ├── gdrive_helper.py        # Google Drive REST API v3 client & text extractors
│   ├── ingest_drive.py         # Google Drive -> ChromaDB indexer
│   ├── drive_mcp_server.py     # Custom FastMCP Server (tools & resources)
│   └── agent_mcp_client.py     # Gemini MCP Client & eval runner
├── scripts/
│   ├── inspect_db.py           # Inspect ChromaDB chunks, metadata & embeddings
│   └── prototypes/             # Earlier v1 / v1.5 standalone versions
├── tests/
│   ├── test_mcp_and_rag.py     # Tier 1: Deterministic MCP, RAG & security tests
│   └── test_agent_e2e.py       # Tier 2: Live LLM trajectory & hallucination evals
├── pytest.ini
├── requirements.txt
└── .env.example
```

## Key Engineering Highlights
- **Decoupled MCP Architecture:** Tools (`list_files`, `search_docs`, `read_full_file`) and resource (`drive://status`) live behind a standard MCP server—compatible with any MCP client (custom Gemini client, Claude Desktop, Cursor).
- **Least-Privilege Security:** Authenticated via Google Cloud Service Account with `drive.readonly` scope limited to a single shared folder, plus file-whitelist & path-traversal validation on reads.
- **Metadata-Filtered RAG:** Supports `.md`, `.txt`, `.pdf`, `.docx`, `.sh`, `.py`, Google Docs, and Google Sheets with folder-level metadata filtering and clickable Drive citations.
- **Performance Optimization:** Uses `AuthorizedSession` (`requests`) with strict HTTP timeouts and a 60-second TTL in-memory Drive file tree cache.
- **Two-Tier `pytest` Evaluation Suite:**
  - **Tier 1 (Deterministic, 0 LLM calls):** Validates MCP tool/resource contracts, ChromaDB retrieval recall, folder metadata isolation, and path-traversal security.
  - **Tier 2 (Live LLM E2E Evals):** Validates tool-routing trajectories, citation enforcement, and zero-hallucination refusal on out-of-scope queries.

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