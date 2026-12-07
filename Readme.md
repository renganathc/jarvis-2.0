# JARVIS 2.0


JARVIS is a club project that connects a local LLM to external tools through MCP (Model Context Protocol).

## Current progress

- FastMCP server using Streamable HTTP.
- Modular tool registration and dynamic tool discovery.
- Basic arithmetic and web search tools, including webpage content retrieval.
- Ollama-based LLM client with multi-round tool calling and structured tool responses.
- Configurable local model through `mcp/config.py`.

The remaining capabilities, including RAG, persistent memory and sandbox execution, are planned for future development.

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/renganathc/jarvis-2.0.git
cd jarvis-2.0
```



### 2. Set up Python

Use Python 3.12 or a compatible version.

```bash
python -m venv virenv
```

Activate the virtual environment:

```powershell
# Windows PowerShell
.\virenv\Scripts\Activate.ps1
```

```bash
# Linux / macOS
source virenv/bin/activate
```

Install the core dependencies:

```bash
python -m pip install fastmcp ollama
```

Install the web search dependencies using the repository's dependency configuration (if provided), or check `mcp/Dockerfile` for the additional packages required by the search tools.

### 3. Install Ollama and download a model

Download Ollama from [ollama.com/download](https://ollama.com/download).

Download a model that supports tool calling, for example:

```bash
ollama pull qwen3:4b
```

Verify the downloaded model:

```bash
ollama list
```

Make sure Ollama is running. If it is not already running, start it in a separate terminal:

```bash
ollama serve
```

### 4. Configure the model

Open `mcp/config.py` and setup an ollama model of your choice`:

```python
MODEL = "ollama_model"
```

You can use another installed Ollama model that supports tool calling without changing the MCP server.

## Running JARVIS

Open two terminals from the repository root and activate the Python environment in both.

**Terminal 1 — Start the MCP server**

```bash
python mcp/server.py
```

The local MCP endpoint is `http://127.0.0.1:8000/mcp`.

**Terminal 2 — Start the LLM client**

```bash
python mcp/llm_client.py
```

Enter a question when prompted. For example:

```text
You: Add 24 and 6.
```

```text
You: Search the web for ESP32 specifications.
```

Web search requires internet access and any configuration required by the search provider. Keep the MCP server and Ollama running while using the client.

## How it works

```text
User query -> LLM client <-> Ollama
                  |
            Streamable HTTP
                  |
             FastMCP server
                  |
            Registered tools
```

The client discovers available MCP tools and passes their definitions to the LLM. The LLM can request a tool, the client executes it through the MCP server, and the result is returned to the LLM to generate an answer. The server and tools remain independent of the model used by the client.

The current LLM client is intended for development and testing.
