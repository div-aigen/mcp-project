
# Plan: GitHub code-reading MCP server

## Context

Goal: an MCP server (Python, `mcp[cli]`) that lets an MCP client (Claude Code / Desktop) read code from the user's GitHub (`github.com/div-aigen`). Current state: `inspect.py` has only imports, an `MCPServer("inspect")` instance and a placeholder base URL; `main.py` is the uv template stub.

## Problems in the current code (fix first)

1. **`inspect.py` shadows the stdlib `inspect` module.** `mcp`, `httpx`, `anyio`, `pydantic` import `inspect`; running from this directory will break with confusing errors. Rename (e.g. `server.py` or a `github_code_inspect/` package).
2. **`import httpx2` is a typo** → `httpx`, and add `httpx` to `pyproject.toml` dependencies (currently only `mcp[cli]>=2.3.0`).
3. **`PAGE_API_BASE = "https://github.com/div-aigen"` is a web URL, not the API.** Use `https://api.github.com` (+ `GITHUB_API_VERSION` header `2022-11-28`).
4. Confirm the `mcp` 2.x import paths (`MCPServer`, `ToolError`) against the installed package; they differ from 1.x (`FastMCP`).

## What is needed to complete the server

### 1. Auth / config

- GitHub Personal Access Token (fine-grained, read-only "Contents" + "Metadata"; classic `repo` scope if private repos across orgs).
- Read from env var `GITHUB_TOKEN` (never hardcode/commit); default owner `div-aigen` via `GITHUB_OWNER`.
- `.gitignore` already exists — make sure `.env` is in it.

### 2. GitHub client helper

- One shared `httpx.AsyncClient` (base URL, `Authorization: Bearer`, `Accept: application/vnd.github+json`, timeout).
- Central `_get()` that maps 401/403/404/rate-limit (`X-RateLimit-Remaining`) to `ToolError` with readable messages.
- Decode base64 file content from the contents API; skip/flag binary and large files (>~1 MB use blob/raw endpoint).

### 3. Tools (start small)

| Tool                                            | GitHub endpoint                                    |
| ----------------------------------------------- | -------------------------------------------------- |
| `list_repos(owner?)`                          | `GET /users/{owner}/repos` (or `/user/repos`)  |
| `get_repo_tree(repo, ref?, path?)`            | `GET /repos/{o}/{r}/git/trees/{ref}?recursive=1` |
| `read_file(repo, path, ref?)`                 | `GET /repos/{o}/{r}/contents/{path}`             |
| `search_code(query, repo?)`                   | `GET /search/code` (needs auth; rate-limited)    |
| `list_branches` / `list_commits` (optional) | `/branches`, `/commits`                        |

Each tool: typed args + docstring (becomes the tool description), truncated output with a size cap, error → `ToolError`.
Optional later: MCP resources (`github://{repo}/{path}`) and a "summarize repo" prompt.

### 4. Entrypoint & packaging

- `mcp.run(transport="stdio")` under `if __name__ == "__main__":` (replace the stub `main.py`, or have `main.py` import and run the server).
- `pyproject.toml`: add `httpx`, optionally a `[project.scripts]` entry; keep `requires-python >=3.13`.
- **stdio caveat:** never `print()` to stdout — it corrupts the protocol; log to stderr.

### 5. Client registration

- Claude Code: `claude mcp add github-inspect -e GITHUB_TOKEN=... -- uv --directory /home/gigantic-hippo/Projects/github_code_inspect run server.py`
- Claude Desktop: equivalent entry in `claude_desktop_config.json`.

### 6. Testing / verification

- `uv run mcp dev server.py` → MCP Inspector: call each tool against a real repo, plus bad-token, missing-repo, and binary-file cases.
- Then register with Claude Code and ask it to read a file from one of your repos end-to-end.
- Optional: pytest with `httpx.MockTransport` for the client helper.

## Suggested build order

Rename file + fix imports → token/config → client helper → `read_file` → `list_repos` → `get_repo_tree` → `search_code` → register & test.
