"""Client for the repository-local IPFS publication transport."""

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.request import ProxyHandler, Request, build_opener

from git import Repo

from .constants import GC_DIRECTORY, IPFS_ADDRESS, IPFS_BARE, IPFS_RPC
from .initialization import _failure
from .repository import ipfs_bare_path
from .result import Failure, FailureReason, Result, Success

if TYPE_CHECKING:
    from .ipfs import IndexDirectory


def _request(
    repo: Repo, method: str, params: dict[str, object], *, timeout: int = 300
) -> Result[dict[str, Any]]:
    """Use private Git-directory discovery even when the web app opens the bare replica."""
    try:
        bare = Path(repo.git_dir).resolve()
        from_bare = repo.bare and bare.name == IPFS_BARE
        state = (bare if from_bare else ipfs_bare_path(repo)) / IPFS_RPC
        port, token = json.loads(state.read_text())
        endpoint = f"http://127.0.0.1:{int(port)}"
        if repo.working_tree_dir:
            location = Path(repo.working_tree_dir) / GC_DIRECTORY / IPFS_ADDRESS
            if location.read_text().strip() != endpoint:
                raise OSError("Stale daemon address for this working repository")
        request = Request(
            endpoint + "/api/rpc",
            data=json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": method,
                    "params": params,
                }
            ).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        )
        with build_opener(ProxyHandler({})).open(request, timeout=timeout) as response:
            reply = json.load(response)
        if "error" in reply:
            error = reply["error"]
            return Failure(FailureReason(error["data"]), error["message"])
        return Success(dict(reply["result"]))
    except Exception as exc:
        return Failure(FailureReason.DAEMON_UNAVAILABLE, f"Cannot contact IPFS daemon: {exc}")


def ping_daemon(repo: Repo) -> Result[dict[str, Any]]:
    """Check authenticated discovery without publishing or contacting Kubo."""
    return _request(repo, "ping", {}, timeout=3)


def request_publish(repo: Repo, branch: str) -> Result[dict[str, str]]:
    from_bare = repo.bare and Path(repo.git_dir).resolve().name == IPFS_BARE
    return _request(repo, "publish-branch", {"branch": branch, "from_bare": from_bare})


def inspect_change_index(directory: Path) -> Result["IndexDirectory"]:
    """Read the shared index through the daemon serving the selected repository."""
    try:
        with Repo(directory, search_parent_directories=True) as repo:
            return _request(repo, "change-index.inspect", {})
    except Exception as exc:
        return _failure(exc)


def publish_branch(directory: Path, branch: str) -> Result[dict[str, str]]:
    try:
        with Repo(directory, search_parent_directories=True) as repo:
            return request_publish(repo, branch)
    except Exception as exc:
        return _failure(exc)
