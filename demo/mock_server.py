"""Deterministic mock MCP server for the Phase 2A demo (no network).

Fixed responses; supports a schema-change mode to demo drift. This is a
MOCK and is deterministic; the real proxy connector is described as
"reliably records traffic through the proxy" — not deterministic capture.
"""

from __future__ import annotations

import copy

from martyslog.connector.proxy import ToolError, ToolTimeout

BASE_TOOLS = [
    {
        "name": "ticket_lookup",
        "version": "1.0.0",
        "description": "Look up a support ticket by id",
        "inputSchema": {"type": "object",
                        "properties": {"ticket_id": {"type": "string"}},
                        "required": ["ticket_id"]},
    },
    {
        "name": "kb_search",
        "version": "1.0.0",
        "description": "Search the knowledge base",
        "inputSchema": {"type": "object",
                        "properties": {"query": {"type": "string"}},
                        "required": ["query"]},
    },
]


class MockMCPServer:
    def __init__(self, fail_tools: set[str] | None = None,
                 timeout_tools: set[str] | None = None):
        self.tools = copy.deepcopy(BASE_TOOLS)
        self.fail_tools = fail_tools or set()
        self.timeout_tools = timeout_tools or set()
        self.call_log: list[dict] = []

    # -- drift demo controls ------------------------------------------------
    def change_schema(self, tool_name: str = "ticket_lookup") -> None:
        """Observable interface change: add a required field."""
        for t in self.tools:
            if t["name"] == tool_name:
                t["inputSchema"]["properties"]["priority"] = {"type": "string"}
                t["inputSchema"]["required"].append("priority")
                t["version"] = "1.1.0"

    def remove_tool(self, tool_name: str) -> None:
        self.tools = [t for t in self.tools if t["name"] != tool_name]

    def add_tool(self, decl: dict) -> None:
        self.tools.append(copy.deepcopy(decl))

    # -- MCP surface ---------------------------------------------------------
    def handle(self, method: str, params: dict):
        if method == "tools/list":
            return {"tools": copy.deepcopy(self.tools)}
        if method == "tools/call":
            name = params.get("name")
            self.call_log.append({"name": name, "arguments": params.get("arguments")})
            if name in self.timeout_tools:
                raise ToolTimeout(f"{name} timed out (mock)")
            if name in self.fail_tools:
                raise ToolError(f"{name} returned error (mock)")
            return {"content": [{"type": "text",
                                 "text": f"mock result for {name}"}]}
        raise ToolError(f"unsupported method: {method}")
