from __future__ import annotations

import os
import re
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, AsyncIterator, Dict, Optional

import yaml
from anyio.streams.memory import MemoryObjectReceiveStream, MemoryObjectSendStream
from mcp import ClientSession
from mcp.client.sse import sse_client
import mcp.types as mcp_types


ENV_PATTERN = re.compile(r"\$\{([^}:]+)(:-([^}]*))?\}")


def _substitute_env(value: str) -> str:
    """Replace `${VAR:-default}` patterns with environment values."""

    def _replace(match: re.Match[str]) -> str:
        var_name = match.group(1)
        default = match.group(3) or ""
        return os.getenv(var_name, default)

    return ENV_PATTERN.sub(_replace, value)


@dataclass
class MCPServerConfig:
    name: str
    label: str
    base_url: str
    sse_path: str = "/sse"
    headers: Dict[str, str] | None = None
    timeout: float = 10.0
    sse_read_timeout: float = 300.0
    description: Optional[str] = None

    def resolved_sse_url(self) -> str:
        url = self.base_url.rstrip("/")
        path = self.sse_path if self.sse_path.startswith("/") else f"/{self.sse_path}"
        return f"{url}{path}"


class MCPRegistry:
    """Registry for configured MCP servers."""

    def __init__(self, config_path: Path) -> None:
        self.config_path = config_path
        self._servers: dict[str, MCPServerConfig] = {}
        self.reload()

    def reload(self) -> None:
        if not self.config_path.exists():
            self._servers = {}
            return

        data = yaml.safe_load(self.config_path.read_text(encoding="utf-8")) or {}
        servers: dict[str, MCPServerConfig] = {}

        for name, raw_config in (data.get("servers") or {}).items():
            base_url = raw_config.get("url") or raw_config.get("base_url")
            if not base_url:
                continue

            if isinstance(base_url, str):
                base_url = _substitute_env(base_url)

            headers: Dict[str, str] | None = None
            if raw_config.get("headers"):
                headers = {}
                for header_name, header_value in raw_config["headers"].items():
                    resolved = _substitute_env(str(header_value))
                    if resolved:
                        headers[header_name] = resolved
                if not headers:
                    headers = None

            sse_path = raw_config.get("sse_path", "/sse")
            if isinstance(sse_path, str):
                sse_path = _substitute_env(sse_path)

            description = raw_config.get("description")
            if isinstance(description, str):
                description = _substitute_env(description)

            timeout = float(raw_config.get("timeout", 10.0))
            sse_read_timeout = float(raw_config.get("sse_read_timeout", 300.0))

            servers[name] = MCPServerConfig(
                name=name,
                label=raw_config.get("label", name),
                base_url=base_url,
                sse_path=sse_path,
                headers=headers,
                timeout=timeout,
                sse_read_timeout=sse_read_timeout,
                description=description,
            )

        self._servers = servers

    def list_servers(self) -> list[MCPServerConfig]:
        return list(self._servers.values())

    def get(self, name: str) -> MCPServerConfig | None:
        return self._servers.get(name)

    @asynccontextmanager
    async def session(
        self, name: str
    ) -> AsyncIterator[ClientSession]:
        config = self.get(name)
        if not config:
            raise KeyError(f"MCP server '{name}' is not configured")

        async with sse_client(
            config.resolved_sse_url(),
            headers=config.headers,
            timeout=config.timeout,
            sse_read_timeout=config.sse_read_timeout,
        ) as streams:
            read_stream, write_stream = streams
            assert isinstance(read_stream, MemoryObjectReceiveStream)
            assert isinstance(write_stream, MemoryObjectSendStream)
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                yield session

    async def list_tools(self, name: str) -> list[dict[str, Any]]:
        async with self.session(name) as session:
            result = await session.list_tools()
            tools = []
            for tool in result.tools:
                tools.append(
                    {
                        "name": tool.name,
                        "description": tool.description,
                        "inputSchema": tool.inputSchema,
                        "annotations": tool.annotations,
                    }
                )
            return tools

    async def call_tool(
        self,
        name: str,
        tool_name: str,
        arguments: Dict[str, Any],
        timeout: Optional[float] = None,
    ) -> list[Dict[str, Any]]:
        async with self.session(name) as session:
            result = await session.call_tool(
                tool_name,
                arguments,
                read_timeout_seconds=None if timeout is None else timeout
                if timeout > 0
                else None,
            )
            return [self._serialize_content(item) for item in result.content]

    def _serialize_content(self, content: mcp_types.Content) -> Dict[str, Any]:
        if isinstance(content, mcp_types.TextContent):
            return {"type": "text", "text": content.text}
        if isinstance(content, mcp_types.ImageContent):
            return {
                "type": "image",
                "data": content.data,
                "mime_type": content.mimeType,
                "name": content.name,
            }
        if isinstance(content, mcp_types.EmbeddedResource):
            return {
                "type": "resource",
                "uri": content.resource.uri,
                "mime_type": content.resource.mimeType,
                "text": content.resource.text,
            }
        return {"type": "unknown", "raw": content.model_dump()}
