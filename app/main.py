from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import Settings, get_settings
from .gemini_client import GeminiClient
from .mcp.registry import MCPRegistry

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"


app = FastAPI(title="Gemini with MCP", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"]
)

app.mount(
    "/static",
    StaticFiles(directory=FRONTEND_DIR),
    name="static",
)

_settings: Settings | None = None
_gemini_client: GeminiClient | None = None
_mcp_registry: MCPRegistry | None = None


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    message: str = Field(..., description="Message to send to Gemini")
    history: List[ChatMessage] = Field(default_factory=list)
    model: Optional[str] = Field(default=None)
    generation_config: Dict[str, Any] | None = None


class MCPCallRequest(BaseModel):
    tool: str = Field(..., description="Name of the tool to invoke")
    arguments: Dict[str, Any] = Field(default_factory=dict)
    timeout: Optional[float] = Field(default=None, ge=0)


class MCPCallResponse(BaseModel):
    content: List[Dict[str, Any]]


class MCPTarget(BaseModel):
    name: str
    label: str
    url: str
    description: Optional[str] = None


async def get_app_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = get_settings()
    return _settings


def get_gemini(settings: Settings) -> GeminiClient:
    global _gemini_client
    if _gemini_client is None:
        if not settings.gemini_api_key:
            raise HTTPException(status_code=500, detail="Gemini API key is not configured.")
        _gemini_client = GeminiClient(settings.gemini_api_key, settings.gemini_model)
    return _gemini_client


def get_registry(settings: Settings) -> MCPRegistry:
    global _mcp_registry
    if _mcp_registry is None:
        config_path = settings.mcp_config_path
        if not config_path.is_absolute():
            config_path = (BASE_DIR / config_path).resolve()
        _mcp_registry = MCPRegistry(config_path)
    return _mcp_registry


@app.get("/", include_in_schema=False)
async def index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/health")
async def health() -> Dict[str, Any]:
    return {"status": "ok"}


@app.post("/api/chat/gemini")
async def chat_with_gemini(
    request: ChatRequest,
    settings: Settings = Depends(get_app_settings),
) -> Dict[str, Any]:
    client = get_gemini(settings)
    try:
        result = await client.send_message(
            request.message,
            [message.model_dump() for message in request.history],
            generation_config=request.generation_config,
            model=request.model,
        )
    except Exception as exc:  # pragma: no cover - runtime error path
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {
        "reply": result.get("text"),
        "raw": result.get("raw"),
        "candidates": result.get("candidates"),
        "model": request.model or settings.gemini_model,
    }


@app.get("/api/mcp/servers", response_model=List[MCPTarget])
async def list_mcp_servers(settings: Settings = Depends(get_app_settings)) -> List[MCPTarget]:
    registry = get_registry(settings)
    servers = []
    for server in registry.list_servers():
        servers.append(
            MCPTarget(
                name=server.name,
                label=server.label,
                url=server.resolved_sse_url(),
                description=server.description,
            )
        )
    return servers


@app.get("/api/mcp/{server_name}/tools")
async def list_server_tools(
    server_name: str,
    settings: Settings = Depends(get_app_settings),
) -> List[Dict[str, Any]]:
    registry = get_registry(settings)
    try:
        return await registry.list_tools(server_name)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # pragma: no cover - runtime error path
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/mcp/{server_name}/call", response_model=MCPCallResponse)
async def call_mcp_tool(
    server_name: str,
    request: MCPCallRequest,
    settings: Settings = Depends(get_app_settings),
) -> MCPCallResponse:
    registry = get_registry(settings)
    try:
        content = await registry.call_tool(
            server_name,
            request.tool,
            request.arguments,
            timeout=request.timeout,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # pragma: no cover - runtime error path
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return MCPCallResponse(content=content)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "7860")),
        reload=False,
    )
