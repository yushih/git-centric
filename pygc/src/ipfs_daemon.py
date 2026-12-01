"""Local daemon lifecycle, discovery, and the publish-branch JSON-RPC adapter."""

import hmac
import json
import logging
import os
import secrets
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from git import Repo

from .library.constants import GC_DIRECTORY, IPFS_ADDRESS, IPFS_LOCK, IPFS_RPC
from .library.initialization import _failure
from .library.ipfs import Replica
from .library.metadata import _Problem
from .library.nodes import ipfs_index
from .library.repository import ipfs_bare_path
from .library.result import Failure, FailureReason, Result, Success


def _atomic(path: Path, value: str) -> None:
    with TemporaryDirectory(dir=path.parent) as tmp:
        stage = Path(tmp) / "value"
        stage.touch(mode=0o600)
        stage.write_text(value)
        os.replace(stage, path)


def run_daemon(directory: Path, gateway: str, key: str) -> Result[None]:
    try:
        import fcntl

        index = ipfs_index(directory)
        if isinstance(index, Failure):
            return index
        if not index.value:
            return Failure(FailureReason.NOT_INITIALIZED, "Run gc ipfs enable first")
        with Repo(directory, search_parent_directories=True) as working:
            if not working.working_tree_dir:
                return Failure(FailureReason.INVALID_ARGUMENT, "Select a working repository")
            path = ipfs_bare_path(working)
            with (path.parent / IPFS_LOCK).open("a") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    return Failure(FailureReason.ID_CONFLICT, "IPFS daemon already running")
                if not path.exists():
                    with TemporaryDirectory(dir=path.parent) as tmp:
                        stage = Path(tmp) / "clone"
                        with Repo.clone_from(
                            working.git_dir, stage, bare=True, no_local=True
                        ) as clone:
                            # A bare clone omits repository-local author settings.
                            with working.config_reader() as reader, clone.config_writer() as writer:
                                for field in ("name", "email"):
                                    if reader.has_option("user", field):
                                        writer.set_value("user", field, reader.get("user", field))
                        stage.rename(path)
                with Repo(path) as bare:
                    replica = Replica(working, bare, index.value, gateway, key)
                    _serve(replica, Path(working.working_tree_dir))
        return Success(None)
    except KeyboardInterrupt:
        return Success(None)
    except Exception as exc:
        return _failure(exc)


def _serve(replica: Replica, worktree: Path) -> None:
    token = secrets.token_urlsafe(32)
    mutex = threading.Lock()
    stop = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            if self.path != "/api/rpc" or not hmac.compare_digest(
                self.headers.get("Authorization", ""), f"Bearer {token}"
            ):
                self.send_error(403)
                return
            identifier = None
            reply: dict[str, object]
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 8192:
                    raise ValueError("Invalid request length")
                call = json.loads(self.rfile.read(size))
                identifier = call["id"]
                if call.get("jsonrpc") != "2.0":
                    raise ValueError("Expected JSON-RPC 2.0")
                params = call["params"]
                result: object
                if call.get("method") == "ping":
                    if params != {}:
                        raise ValueError("Ping takes no parameters")
                    result = {}
                elif call.get("method") == "change-index.inspect":
                    if params != {}:
                        raise ValueError("Inspection takes no parameters")
                    with mutex:
                        result = replica.inspect_index()
                elif call.get("method") == "publish-branch":
                    branch, bare = params["branch"], params.get("from_bare", False)
                    if not isinstance(branch, str) or not isinstance(bare, bool):
                        raise ValueError("Invalid publish-branch parameters")
                    with mutex:
                        result = replica.publish(branch, bare)
                else:
                    raise ValueError("Unknown daemon method")
                reply = {"result": result}
            except Exception as exc:
                reason = exc.reason if isinstance(exc, _Problem) else _failure(exc).reason
                if isinstance(exc, (KeyError, TypeError, ValueError)):
                    reason = FailureReason.INVALID_ARGUMENT
                reply = {"error": {"code": -32000, "message": str(exc), "data": reason.value}}
            payload = json.dumps({"jsonrpc": "2.0", "id": identifier, **reply}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    def poll() -> None:
        while not stop.is_set():
            try:
                with mutex:
                    replica.poll()
            except Exception:
                logging.getLogger(__name__).exception("IPFS poll failed")
            stop.wait(30)

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        port = server.server_port
        discovery = worktree / GC_DIRECTORY / IPFS_ADDRESS
        discovery.parent.mkdir(exist_ok=True)
        if discovery.parent.is_symlink():
            raise ValueError("Invalid daemon discovery directory")
        private = Path(replica.repo.git_dir) / IPFS_RPC
        _atomic(private, json.dumps([port, token]))
        _atomic(discovery, f"http://127.0.0.1:{port}\n")
        thread = threading.Thread(target=poll)
        thread.start()
        try:
            server.serve_forever()
        finally:
            stop.set()
            thread.join()
            private.unlink(missing_ok=True)
            discovery.unlink(missing_ok=True)
