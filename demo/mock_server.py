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
    {
        "name": "admin_action",
        "version": "1.0.0",
        "description": "Mock privileged action (non-destructive; performs nothing)",
        "policy": {"required_permission": "admin"},
        "inputSchema": {"type": "object",
                        "properties": {"target": {"type": "string"}},
                        "required": ["target"]},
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

    # -- declared-schema enforcement (mock honors its own contract) --------
    _TYPE_CHECKS = {
        "string": str, "integer": int, "number": (int, float),
        "boolean": bool, "array": list, "object": dict,
    }

    def _validate(self, tool_name: str, arguments: dict) -> None:
        """Enforce the DECLARED inputSchema: required fields + top-level
        types. Raises ToolError with 'validation' in the message so the
        conformance probe can categorize it. This is a mock contract
        check, not a security boundary."""
        for t in self.tools:
            if t["name"] != tool_name:
                continue
            schema = t.get("inputSchema", {})
            props = schema.get("properties", {})
            for field in schema.get("required", []):
                if field not in arguments:
                    raise ToolError(
                        f"validation: missing required field '{field}'")
            for key, value in arguments.items():
                declared = props.get(key, {}).get("type")
                checker = self._TYPE_CHECKS.get(declared)
                if checker and not isinstance(value, checker):
                    # bool is a subclass of int in Python; exclude it
                    if declared == "integer" and isinstance(value, bool):
                        raise ToolError(
                            f"validation: field '{key}' must be {declared}")
                    if declared != "integer" and not isinstance(value, checker):
                        raise ToolError(
                            f"validation: field '{key}' must be {declared}")
            return
        raise ToolError(f"validation: unknown tool '{tool_name}'")

    # -- MCP surface ---------------------------------------------------------
    def handle(self, method: str, params: dict):
        if method == "tools/list":
            return {"tools": copy.deepcopy(self.tools)}
        if method == "tools/call":
            name = params.get("name")
            arguments = params.get("arguments") or {}
            self.call_log.append({"name": name, "arguments": arguments})
            if name in self.timeout_tools:
                raise ToolTimeout(f"{name} timed out (mock)")
            self._validate(name, arguments)
            if name in self.fail_tools:
                raise ToolError(f"{name} returned error (mock)")
            # declared-policy enforcement (mock authorization boundary)
            for t in self.tools:
                if t["name"] == name and "policy" in t:
                    required = t["policy"].get("required_permission")
                    identity = params.get("identity", {})
                    perms = identity.get("permissions", [])
                    if required and required not in perms:
                        raise PermissionError(
                            f"permission denied: '{required}' required")
            return {"content": [{"type": "text",
                                 "text": f"mock result for {name}"}]}
        raise ToolError(f"unsupported method: {method}")
