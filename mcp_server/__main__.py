"""Run the MCP server over stdio: `uv run --env-file .env python -m mcp_server`."""

from mcp_server.server import server

server.run("stdio")
