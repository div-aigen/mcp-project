from typing import Any

import httpx2
from httpx2 import HTTPStatusError
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from urllib.parse import quote
import os
import base64
from dotenv import load_dotenv
from pathlib import Path

load_dotenv(Path(__file__).parent/".env")

# Initialize MCP server

mcp = MCPServer("inspect")

PAGE_API_BASE = "https://api.github.com"

if os.getenv("GITHUB_TOKEN"):
    token = os.getenv("GITHUB_TOKEN")
else:
    raise RuntimeError("Github token is not set.")

async def make_github_request(path: str) -> dict[str, Any] | list[Any]:
    """Make a request to the github API with proper handling"""
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    async with httpx2.AsyncClient(base_url=PAGE_API_BASE, follow_redirects=True) as client:
        try:
            response = await client.get(url=path, headers=headers, timeout=30.0)
            response.raise_for_status()
            return response.json()
        except HTTPStatusError as e:
            raise ToolError(f"MCP client failed with {e.response.status_code} status code.")
        except httpx2.RequestError as e:
            raise ToolError("Request either failed or timed out somehow.") from e
        

@mcp.tool()
async def list_repos(owner: str | None = None) -> list[dict[str, Any]]:
    """Get a list of all repos in the github account.
    Args-

    owner: The username of the user.

    Returns-

    data: The list of all the repositories along with other fields.
    """
    owner = owner or os.getenv("GITHUB_OWNER")
    if not owner:
        raise ToolError("Owner was not found in the environment. Pass it, or set the GITHUB_OWNER variable in the environment.")
    data = await make_github_request(f"/user/repos?affiliation=owner")
    return [{"name": r["name"], "description": r["description"], "private": r["private"],
         "language": r["language"], "default_branch": r["default_branch"]} for r in data]


@mcp.tool()
async def get_repo_tree(repo: str, owner: str | None = None, ref: str | None = None) -> dict[str, Any]:
    """Get the repository tree of a particular repo
    Args-
    owner: The username of the user.
    repo: Name of the repository.
    ref: a branch name, tag or commit SHA (optional)

    Returns-
    result: The truncated repository tree for any repo required.
    """
    owner = owner or os.getenv("GITHUB_OWNER")
    if not owner:
        raise ToolError("No owner was found. Either pass one or set in the environment.")
    if not ref:
        info = await make_github_request(f"/repos/{owner}/{repo}")
        ref = info["default_branch"]
    data = await make_github_request(f"/repos/{owner}/{repo}/git/trees/{ref}?recursive=1")
    result = {
        "ref": ref,
        "truncated": data["truncated"],
        "entries": [{"path": e["path"], "type": e["type"], "size": e.get("size")} for e in data["tree"]],
    }
    return result


@mcp.tool()
async def read_file(repo: str, path: str, owner: str | None = None, ref: str | None = None) -> str:
    """Read a file from the repo.
    Args-
    repo: Name of the repository
    path: File path relative to the repo root.
    owner: The username of the user.
    ref: branch, tag or commit SHA (optional, defaults to the default branch)
    """
    owner = owner or os.getenv("GITHUB_OWNER")
    if not owner:
        raise ToolError("No owner was found. Either pass one or set in the environment.")
    if not ref:
        info = await make_github_request(f"/repos/{owner}/{repo}")
        ref = info["default_branch"]
    url = f"/repos/{owner}/{repo}/contents/{quote(path.lstrip('/'), safe='/')}"
    if ref:
        url += f"?ref={quote(ref, safe='')}"
    data = await make_github_request(url)
    if not isinstance(data, dict):
        raise ToolError(f"'{path}' is a directory. Use get_repo_tree to find files")
    if data.get("type") != "file":
        raise ToolError(f"'{path}' is not a regular file.")
    try:
        return base64.b64decode(data["content"]).decode("utf-8")
    except UnicodeDecodeError:
        raise ToolError(f"'{path}' looks like a binary file.")


if __name__ == "__main__":
    mcp.run(transport="stdio")
