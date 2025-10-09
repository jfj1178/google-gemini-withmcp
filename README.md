# Gemini with MCP

A single-port FastAPI application that lets you chat with Google Gemini models and call tools from Model Context Protocol (MCP) servers from the same web UI. The service is optimised for Hugging Face Docker Spaces where only one HTTP port is exposed, runs without elevated privileges, and avoids WebSocket traffic by relying on HTTP/SSE.

## Features

- **Gemini chat interface** – talk to any Gemini model by setting the `GEMINI_API_KEY` and optional model override.
- **MCP tooling** – connect to remote MCP servers (over Server Sent Events) and invoke their tools from the browser.
- **Pre-configured connectors** – includes registry entries for the Hugging Face MCP reference server and the [coleam00/mcp-crawl4ai-rag](https://github.com/coleam00/mcp-crawl4ai-rag) server.
- **Single port, rootless** – the app, static assets, and MCP proxy run via the same FastAPI instance and ship in a non-root Docker image suited for Hugging Face.

## Quick start

### 1. Environment variables

Create a `.env` file (optional but recommended) with the values you need:

```env
GEMINI_API_KEY=your_gemini_key
# Optional overrides
GEMINI_MODEL=gemini-1.5-flash
# MCP connectors
HUGGINGFACE_API_TOKEN=your_hf_token
HUGGINGFACE_MCP_URL=https://your-hf-space.hf.space/mcp
CRAWL4AI_RAG_MCP_URL=https://your-crawl4ai-server.example.com
CRAWL4AI_RAG_TOKEN=optional-auth-token
```

You can customise the MCP registry file via `MCP_CONFIG_PATH`. By default the app loads [`config/mcp_servers.yaml`](config/mcp_servers.yaml) which already contains the Hugging Face and Crawl4AI connectors.

### 2. Run locally

Install dependencies and start the API:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 7860
```

Open <http://localhost:7860> to access the UI.

### 3. Docker build

```bash
docker build -t gemini-with-mcp .
docker run --rm -p 7860:7860 --env-file .env gemini-with-mcp
```

The container runs as a non-root user (`appuser`) and exposes only the configured `$PORT` (default `7860`).

### 4. Deploying to Hugging Face Docker Spaces

1. Create a new **Docker Space**.
2. Upload this repository.
3. Set the environment variables in the Space settings (at minimum `GEMINI_API_KEY`, plus MCP tokens/URLs if required).
4. Hugging Face automatically calls `docker build` and runs the container. The app listens on `$PORT` and uses HTTP + SSE only, so it is compatible with Spaces which disallow WebSockets.

## MCP registry file

The default registry lists the two requested servers. Edit [`config/mcp_servers.yaml`](config/mcp_servers.yaml) to point at your actual deployments:

```yaml
servers:
  huggingface:
    label: "Hugging Face MCP"
    url: ${HUGGINGFACE_MCP_URL:-https://huggingface.co/mcp}
    sse_path: ${HUGGINGFACE_MCP_SSE_PATH:-/sse}
    headers:
      Authorization: "Bearer ${HUGGINGFACE_API_TOKEN:-}"
  crawl4ai:
    label: "Crawl4AI RAG MCP"
    url: ${CRAWL4AI_RAG_MCP_URL:-http://127.0.0.1:8051}
    headers:
      Authorization: "${CRAWL4AI_RAG_TOKEN:-}"
```

The backend resolves `${VAR:-default}` placeholders with environment variables at runtime and opens an SSE connection whenever you call a tool. This keeps all traffic on the single FastAPI port.

## API summary

| Endpoint | Description |
| --- | --- |
| `GET /` | Static front-end for the chat + MCP UI. |
| `POST /api/chat/gemini` | Send a message to Gemini. Accepts history, model override, and optional generation config. |
| `GET /api/mcp/servers` | List configured MCP targets (from the registry file). |
| `GET /api/mcp/{name}/tools` | List tools exposed by a server. |
| `POST /api/mcp/{name}/call` | Invoke a tool with JSON arguments and return its content payload. |

## Development tips

- The FastAPI app automatically reloads the MCP registry on startup; edit `config/mcp_servers.yaml` and restart to refresh.
- Tool arguments must be valid JSON. The front-end shows raw JSON results for transparency.
- Hugging Face Spaces do not allow WebSockets; the MCP library communicates via HTTP + SSE which is compliant.

## License

This project is released under the [MIT License](LICENSE).
