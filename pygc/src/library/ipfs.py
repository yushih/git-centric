"""Git snapshot and shared-index replication for trusted IPFS participants."""

import json
import logging
import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from shutil import rmtree
from tempfile import TemporaryDirectory
from urllib.parse import quote, unquote, urlsplit

from git import Git, Repo
from git.exc import GitCommandError

from .consensus import _reconcile
from .constants import (
    GC_BRANCH,
    IPFS_BRANCHES,
    IPFS_CID,
    IPFS_FETCH,
    IPFS_HISTORY,
    IPFS_PEER_ADDRESS,
    IPFS_PENDING,
    IPFS_PUBLISHED,
    IPFS_RECEIVED,
)
from .initialization import _branch_oid, _has_gc_directory
from .metadata import _Problem, _reject, branch_ref
from .result import FailureReason

log = logging.getLogger(__name__)


def _identifier(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9]+", value):
        raise ValueError("Invalid IPFS identifier")
    return value


def _kubo(*args: str) -> str:
    try:
        result = subprocess.run(["ipfs", *args], capture_output=True, text=True, timeout=90)
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError(f"Kubo timed out during {args[0]}") from exc
    if result.returncode:
        raise OSError(result.stderr.strip() or "Kubo command failed")
    return result.stdout.strip()


def _snapshot(repo: Repo, tips: dict[str, str], target: Path) -> None:
    # Import by object ID over Git transport. A filesystem clone could copy
    # private refs, unrelated loose objects, or packs containing unpublished work.
    Git().init("--bare", "--template=", str(target))
    with Repo(target) as export:
        for branch, oid in sorted(tips.items()):
            export.git.fetch(
                "--no-tags",
                "--no-write-fetch-head",
                repo.git_dir,
                f"{oid}:{branch_ref(repo, branch)}",
            )
        export.git.symbolic_ref(
            "HEAD", branch_ref(repo, "main" if "main" in tips else sorted(tips)[0])
        )
        export.git.update_server_info()


def _advance(
    repo: Repo, branch: str, incoming: str, peer: str = "working repository"
) -> tuple[str, bool]:
    ref = branch_ref(repo, branch)
    old = _branch_oid(repo, ref)
    if old is None:
        if branch == GC_BRANCH and not _has_gc_directory(repo, incoming):
            _reject(FailureReason.INVALID_METADATA, f"Missing Git-centric directory on {peer}")
        repo.git.update_ref(ref, incoming, "0" * len(incoming))
        return incoming, False
    # Use the same ancestry, merge-tree and compare-and-swap semantics as Git peers.
    tip = _reconcile(repo, old, incoming, peer, ref)
    if tip is None:
        _reject(FailureReason.CONFLICT_CHANGE, f"Conflict reconciling branch {branch}")
    return tip, tip not in (old, incoming)


def _records(root: Path) -> Iterator[tuple[str, str, str, str]]:
    # Reject links before accessing any files or copying this index into IPFS.
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Expected a shared index directory")
    for item in root.rglob("*"):
        if item.is_symlink() or not (item.is_dir() or item.is_file()):
            raise ValueError("Invalid entry in shared index")
    for node in sorted(root.iterdir()):
        peer = _identifier(node.name)
        cid = _identifier((node / IPFS_CID).read_text().strip())
        if not (node / IPFS_PEER_ADDRESS).is_file():
            raise ValueError(f"Missing address for {peer}")
        for entry in sorted((node / IPFS_BRANCHES).iterdir()):
            history = entry / IPFS_HISTORY
            branch = unquote(history.parent.name)
            if quote(branch, safe="") != history.parent.name:
                raise ValueError("Invalid encoded branch")
            oid = history.read_text().strip()
            if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", oid):
                raise ValueError("Invalid advertised Git object ID")
            yield peer, cid, branch, oid


type IndexDirectory = dict[str, str | IndexDirectory]


def _directory_contents(root: Path) -> IndexDirectory:
    # The caller has validated the tree, including rejecting symlinks.
    return {
        path.name: _directory_contents(path) if path.is_dir() else path.read_bytes().decode("utf-8")
        for path in sorted(root.iterdir())
    }


class Replica:
    """The daemon serializes calls to this object across polling and RPC."""

    def __init__(self, working: Repo, bare: Repo, name: str, gateway: str, key: str):
        self.working = working
        self.repo = bare
        self.name = _identifier(name)
        self.gateway = gateway.rstrip("/")
        if urlsplit(self.gateway).scheme not in {"http", "https"}:
            raise ValueError("Expected an HTTP(S) IPFS gateway URL")
        self.key = key
        listing = _kubo("key", "list", "-l", "--ipns-base=base36")
        for line in listing.splitlines():
            # Kubo prints the public ID first, followed by the full alias.
            match line.split(maxsplit=1):
                case [actual_id, alias] if alias == key:
                    if actual_id != name:
                        raise ValueError(
                            f"Kubo key alias {key!r} has public ID {actual_id!r}, "
                            f"but the configured IPNS name is {name!r}"
                        )
                    break
        else:
            raise ValueError(
                f"Kubo key alias {key!r} was not found in the local keystore "
                f"(configured IPNS name {name!r})"
            )
        identity = json.loads(_kubo("id"))
        self.peer = _identifier(identity["ID"])
        self.addresses = identity["Addresses"]
        self.last_index: str | None = None
        self.pending = Path(bare.git_dir) / IPFS_PENDING

    def _resolve(self) -> str:
        path = _kubo("name", "resolve", "--nocache", f"/ipns/{self.name}")
        if not path.startswith("/ipfs/"):
            raise ValueError("IPNS must resolve to an IPFS directory")
        return _identifier(path.removeprefix("/ipfs/"))

    def _read_index(self, root: Path, cid: str) -> list[tuple[str, str, str, str]]:
        _kubo("get", "-o", str(root), cid)
        # Validate everything before modifying refs or republishing another peer's entry.
        return list(_records(root))

    def inspect_index(self) -> IndexDirectory:
        """Read one immutable index without running reconciliation or pending writes."""
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "index"
            self._read_index(root, self._resolve())
            return _directory_contents(root)

    def _queue(self, branch: str, tip: str) -> None:
        # Write the intent before advancing the advertised ref. A restart can
        # replay either half after an interrupted publication.
        staging = self.pending.with_suffix(".tmp")
        staging.write_text(json.dumps([branch, tip]))
        staging.replace(self.pending)

    def flush(self) -> str:
        branch, tip = json.loads(self.pending.read_text())
        self.repo.git.update_ref(IPFS_PUBLISHED + branch, tip)
        tips = {
            line.split(" ", 1)[0].removeprefix(IPFS_PUBLISHED): line.split(" ", 1)[1]
            for line in self.repo.git.for_each_ref(
                "--format=%(refname) %(objectname)", IPFS_PUBLISHED
            ).splitlines()
        }
        with TemporaryDirectory() as tmp:
            index = Path(tmp) / "index"
            self._read_index(index, self._resolve())
            export = Path(tmp) / "repo.git"
            _snapshot(self.repo, tips, export)
            cid = _identifier(_kubo("add", "-Qr", str(export)))
            node = index / self.peer
            node.mkdir(exist_ok=True)
            (node / IPFS_PEER_ADDRESS).write_text("\n".join(self.addresses))
            (node / IPFS_CID).write_text(cid)
            # The CID and every branch announcement for this node describe
            # exactly the same immutable repository, including after a restart.
            if (node / IPFS_BRANCHES).exists():
                rmtree(node / IPFS_BRANCHES)
            for name, oid in tips.items():
                history = node / IPFS_BRANCHES / quote(name, safe="") / IPFS_HISTORY
                history.parent.mkdir(parents=True)
                history.write_text(oid)
            index_cid = _identifier(_kubo("add", "-Qr", str(index)))
            _kubo("name", "publish", f"--key={self.key}", f"/ipfs/{index_cid}")
        self.pending.unlink()
        return cid

    def publish(self, branch: str, from_bare: bool) -> dict[str, str]:
        if self.pending.exists():
            self.flush()
        ref = branch_ref(self.repo, branch)
        source = self.repo if from_bare else self.working
        tip = _branch_oid(source, ref)
        if tip is None:
            _reject(FailureReason.BRANCH_NOT_FOUND, f"Unknown branch {branch}")
        if not from_bare:
            self.repo.git.fetch("--no-tags", self.working.git_dir, tip)
            tip, _ = _advance(self.repo, branch, tip)
        self._queue(branch, tip)
        return {"branch": branch, "tip": tip, "cid": self.flush()}

    def poll(self) -> None:
        if self.pending.exists():
            self.flush()
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "index"
            version = self._resolve()
            if version == self.last_index:
                return
            complete = True
            for peer, cid, branch, oid in self._read_index(root, version):
                if peer == self.peer:
                    continue
                try:
                    ref = branch_ref(self.repo, branch)
                    old = _branch_oid(self.repo, ref)
                    if old:
                        try:
                            self.repo.git.merge_base("--is-ancestor", oid, old)
                        except GitCommandError as exc:
                            # Missing objects and divergent tips both require a fetch.
                            if exc.status not in (1, 128):
                                raise
                        else:
                            self.repo.git.update_ref(f"{IPFS_RECEIVED}{peer}/{branch}", oid)
                            continue
                    # This private ref belongs to the single daemon. Other bare-repo
                    # consumers can use FETCH_HEAD without affecting verification.
                    self.repo.git.fetch(
                        "--no-tags",
                        "--no-write-fetch-head",
                        "--no-recurse-submodules",
                        f"{self.gateway}/ipfs/{cid}",
                        f"+{ref}:{IPFS_FETCH}",
                        kill_after_timeout=90,
                    )
                    if self.repo.git.rev_parse(IPFS_FETCH + "^{commit}") != oid:
                        raise ValueError("Fetched branch differs from shared index")
                    public_refs = self.repo.git.for_each_ref(
                        "--format=%(objectname)", IPFS_RECEIVED, IPFS_PUBLISHED
                    ).splitlines()
                    self.repo.git.update_ref(f"{IPFS_RECEIVED}{peer}/{branch}", oid)
                    tip, merged = _advance(self.repo, branch, oid, peer)
                    # Only reannounce a merge when the previous local parent
                    # was public. A web edit or an initial clone can be private.
                    if merged and old in public_refs:
                        self._queue(branch, tip)
                        self.flush()
                except _Problem as exc:
                    complete = False
                    message = f"{peer}: {exc}"
                    log.error("\033[31m%s\033[0m" if sys.stderr.isatty() else "%s", message)
                except Exception:
                    complete = False
                    log.exception("Cannot reconcile %s from %s", branch, peer)
                    if self.pending.exists():
                        raise
            if complete:
                self.last_index = version
