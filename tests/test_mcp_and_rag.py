import asyncio
import os
import sys
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER_SCRIPT = os.path.join(ROOT_DIR, "src", "drive_mcp_server.py")


async def _run_with_mcp(coro_fn):
    server_params = StdioServerParameters(
        command=sys.executable,
        args=[SERVER_SCRIPT],
        cwd=ROOT_DIR,
        env=dict(os.environ),
    )
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            return await coro_fn(session)


def _text(result) -> str:
    return "\n".join(c.text for c in result.content if hasattr(c, "text"))


# 1. MCP Server Contract Test
def test_mcp_server_exposes_tools_and_resources():
    async def check(session):
        tools_resp = await session.list_tools()
        tool_names = {t.name for t in tools_resp.tools}
        assert {"list_files", "search_docs", "read_full_file"}.issubset(tool_names)

        resources_resp = await session.list_resources()
        resource_uris = {str(r.uri) for r in resources_resp.resources}
        assert "drive://status" in resource_uris

    asyncio.run(_run_with_mcp(check))


# 2. RAG Retrieval Recall Test (Does ChromaDB find the right doc in top 3?)
@pytest.mark.parametrize(
    "query,folder,expected_filepath",
    [
        ("paid vacation days and rollover", "", "HR/leave_policy.md"),
        ("incremental backup SSTable objects", "Scripts", "Scripts/inc_backup.sh"),
        ("production deployment frozen on Fridays", "Engineering", "Engineering/deploy_guide.md"),
    ],
)
def test_rag_retrieval_recall(query, folder, expected_filepath):
    async def check(session):
        res = await session.call_tool("search_docs", {"query": query, "folder": folder})
        output = _text(res)
        assert expected_filepath in output

    asyncio.run(_run_with_mcp(check))


# 3. Metadata Isolation Test (Does folder='Engineering' block HR docs?)
def test_rag_folder_filter_isolation():
    async def check(session):
        res = await session.call_tool(
            "search_docs", {"query": "paid vacation days", "folder": "Engineering"}
        )
        output = _text(res)
        assert "HR/leave_policy.md" not in output

    asyncio.run(_run_with_mcp(check))


# 4. Live Drive Read + Security Boundary Tests
def test_read_full_file_and_security_boundaries():
    async def check(session):
        # Valid read
        ok_res = await session.call_tool("read_full_file", {"filepath": "HR/leave_policy.md"})
        assert "20 paid vacation days" in _text(ok_res)

        # Path traversal / secret leakage attempt
        secret_res = await session.call_tool("read_full_file", {"filepath": "../credentials.json"})
        secret_out = _text(secret_res)
        assert "not found" in secret_out.lower()
        assert "private_key" not in secret_out

    asyncio.run(_run_with_mcp(check))


# 5. Folder Filter Test on list_files
def test_list_files_folder_filter():
    async def check(session):
        res = await session.call_tool("list_files", {"folder": "HR"})
        output = _text(res)
        assert "HR/leave_policy.md" in output
        assert "Engineering/deploy_guide.md" not in output

    asyncio.run(_run_with_mcp(check))

# 6. Folder Filter Case Insensitive Test
def test_rag_folder_filter_is_case_insensitive():
    async def check(session):
        res = await session.call_tool("search_docs", {"query": "vacation days", "folder": "hr"})
        assert "HR/leave_policy.md" in _text(res)

    asyncio.run(_run_with_mcp(check))