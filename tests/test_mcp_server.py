"""
Serveur MCP lance comme un vrai client le ferait : processus separe, transport
stdio, client du SDK officiel. Corpus d'exemple, sans cle ni reseau.
"""

import asyncio
import json
import os
import sys

from tests.conftest import EXAMPLE_CORPUS, PROJECT_ROOT
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def run_session(tmp_path, scenario):
    env = {
        **os.environ,
        "RAG_COURSES_DIR": str(EXAMPLE_CORPUS),
        "RAG_CHROMA_DIR": str(tmp_path / "absent"),
        # Definies mais vides : .env ne les remplace pas.
        "VERTEX_API_KEY": "",
        "OPENAI_API_KEY": "",
    }
    params = StdioServerParameters(
        command=sys.executable, args=["mcp_server.py"], env=env, cwd=str(PROJECT_ROOT),
    )

    async def main():
        async with stdio_client(params) as streams, ClientSession(*streams) as session:
            await session.initialize()
            return await scenario(session)

    return asyncio.run(asyncio.wait_for(main(), timeout=90))


def test_official_client_lists_and_calls_the_tools(tmp_path):
    async def scenario(session):
        tools = await session.list_tools()
        subjects = await session.call_tool("list_subjects", {})
        found = await session.call_tool(
            "search_courses", {"question": "complexite du tri fusion", "max_results": 2},
        )
        filtered = await session.call_tool(
            "search_courses", {"question": "complexite", "subject": "Logique & Prolog"},
        )
        unknown = await session.call_tool(
            "search_courses", {"question": "tri", "subject": "Cuisine"},
        )
        return tools, subjects, found, filtered, unknown

    tools, subjects, found, filtered, unknown = run_session(tmp_path, scenario)

    assert {tool.name for tool in tools.tools} == {"list_subjects", "search_courses"}
    assert "Algorithmique" in [item.text for item in subjects.content]

    result = json.loads(found.content[0].text)
    assert result["method"] == "bm25"
    assert result["passages"][0]["file"] == "cours_tris.txt"
    assert "tri fusion" in result["passages"][0]["text"].lower()

    passages = json.loads(filtered.content[0].text)["passages"]
    assert all(p["subject"] == "Logique & Prolog" for p in passages)

    assert unknown.isError
    assert "Matiere inconnue" in unknown.content[0].text
