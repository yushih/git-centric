"""Local registry of participating Git repositories on the metadata branch."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from git import Repo
from git.exc import GitCommandError

from . import policy
from .constants import (
    GC_DIRECTORY,
    GIT_REGULAR_FILE_MODE,
    IPFS_INDEX,
    IPFS_NODE,
    NODE_URL_FILE,
    NODES_DIRECTORY,
)
from .initialization import _branch_oid, _failure, _has_gc_directory
from .metadata import (
    Entries,
    _blob,
    _Problem,
    _reject,
    _subtree,
    _tree,
    _write_tree,
    prepare_commit,
    publish_commit,
)
from .result import Failure, FailureReason, Result, Success


@dataclass(frozen=True)
class Node:
    name: str
    url: str


@dataclass(frozen=True)
class NodeSnapshot:
    metadata_tip: str
    nodes: list[Node]


def _validate(node: Node, reason: FailureReason) -> None:
    # Names are literal tree components. Endpoints are opaque Git addresses.
    name = node.name
    if (
        not name.strip()
        or not name.isprintable()
        or "/" in name
        or "\\" in name
        or name.lower() in {".", "..", ".git"}
    ):
        _reject(reason, "Expected a printable node name suitable for a single directory")
    if not node.url.strip() or not node.url.isprintable():
        _reject(reason, "Expected a nonblank printable node URL")


class _Registry:
    def __init__(self, repo: Repo, expected_tip: str | None = None):
        self.expected_tip = expected_tip
        self.repo = repo
        parent = _branch_oid(repo)
        if expected_tip is not None and parent != expected_tip:
            _reject(FailureReason.STALE_SNAPSHOT, "Reload the node registry")
        if parent is None or not _has_gc_directory(repo, parent):
            _reject(FailureReason.NOT_INITIALIZED, "Run gc init first")
        self.parent = parent
        self.root = _tree(repo, parent)
        self.gc = _subtree(repo, self.root, GC_DIRECTORY)
        self.entries: Entries = _subtree(repo, self.gc, NODES_DIRECTORY)
        self.nodes = []
        self.index_name: str | None = None
        for name in sorted(self.entries):
            files = _subtree(repo, self.entries, name)
            if name == IPFS_NODE and IPFS_INDEX in files:
                mode, kind, oid = files[IPFS_INDEX]
                if len(files) != 1 or (mode, kind) != (GIT_REGULAR_FILE_MODE, "blob"):
                    _reject(FailureReason.INVALID_METADATA, "Invalid shared IPNS index record")
                try:
                    self.index_name = (
                        repo.odb.stream(bytes.fromhex(oid)).read().decode("ascii").strip()
                    )
                except UnicodeDecodeError:
                    _reject(FailureReason.INVALID_METADATA, "Invalid IPNS name")
                if not self.index_name.isascii() or not self.index_name.isalnum():
                    _reject(FailureReason.INVALID_METADATA, "Invalid IPNS name")
                continue
            entry = files.get(NODE_URL_FILE)
            if entry is None or entry[:2] != (GIT_REGULAR_FILE_MODE, "blob"):
                _reject(FailureReason.INVALID_METADATA, f"Missing or invalid URL file for {name}")
            try:
                # Accept the conventional final newline in hand-written URL files.
                url = repo.odb.stream(bytes.fromhex(entry[2])).read().decode().removesuffix("\n")
            except UnicodeDecodeError:
                _reject(FailureReason.INVALID_METADATA, f"Invalid UTF-8 URL for {name}")
            node = Node(name, url)
            _validate(node, FailureReason.INVALID_METADATA)
            self.nodes.append(node)

    def add(self, node: Node) -> Node:
        _validate(node, FailureReason.INVALID_ARGUMENT)
        if node.name == IPFS_NODE:
            _reject(FailureReason.INVALID_ARGUMENT, "Reserved IPFS node name")
        if node.name in self.entries:
            _reject(FailureReason.ID_CONFLICT, f"Node already exists: {node.name}")
        policy.require(policy.RegisterNode(name="nodes.add", url=node.url), self.repo, self.parent)
        self.entries[node.name] = _write_tree(
            self.repo, {NODE_URL_FILE: _blob(self.repo, node.url)}
        )
        self.save(f"add node {node.name}")
        return node

    def edit(self, name: str, url: str | None) -> Node:
        node = next((item for item in self.nodes if item.name == name), None)
        if node is None:
            _reject(FailureReason.NOT_FOUND, f"Unknown node: {name}")
        if url is None:
            policy.require(
                policy.NodeTarget(name="nodes.remove", node_id=name, url=node.url),
                self.repo,
                self.parent,
            )
            del self.entries[name]
            self.save(f"remove node {name} at {node.url}")
            return node
        updated = Node(name, url)
        _validate(updated, FailureReason.INVALID_ARGUMENT)
        policy.require(
            policy.NodeTarget(name="nodes.change_url", node_id=name, url=url),
            self.repo,
            self.parent,
        )
        if node.url != url:
            entry = _subtree(self.repo, self.entries, name)
            entry[NODE_URL_FILE] = _blob(self.repo, url)
            self.entries[name] = _write_tree(self.repo, entry)
            self.save(f"change URL for node {name} to {url}")
        return updated

    def save(self, message: str) -> None:
        commit = prepare_commit(
            self.repo,
            self.root,
            self.gc,
            self.entries,
            NODES_DIRECTORY,
            self.parent,
            message,
        )
        # Publish against the snapshot we validated, preserving concurrent additions.
        try:
            publish_commit(self.repo, commit, self.parent)
        except GitCommandError:
            if self.expected_tip is not None and _branch_oid(self.repo) != self.parent:
                _reject(FailureReason.STALE_SNAPSHOT, "Reload the node registry")
            raise


def _run[T](
    directory: str | Path, operation: Callable[[_Registry], T], expected_tip: str | None = None
) -> Result[T]:
    try:
        with Repo(
            Path(directory).absolute(), search_parent_directories=True, expand_vars=False
        ) as repo:
            return Success(operation(_Registry(repo, expected_tip)))
    except _Problem as exc:
        return Failure(exc.reason, str(exc))
    except Exception as exc:
        return _failure(exc)


def add_node(
    name: str, url: str, directory: str | Path = ".", *, expected_tip: str | None = None
) -> Result[Node]:
    """Register one uniquely named endpoint without contacting it."""
    return _run(directory, lambda registry: registry.add(Node(name, url)), expected_tip)


def list_nodes(directory: str | Path = ".") -> Result[list[Node]]:
    """Read all registered endpoints from one committed snapshot, ordered by name."""

    return _run(directory, lambda registry: registry.nodes)


def change_node_url(
    name: str, url: str, directory: str | Path = ".", *, expected_tip: str | None = None
) -> Result[Node]:
    return _run(directory, lambda registry: registry.edit(name, url), expected_tip)


def remove_node(
    name: str, directory: str | Path = ".", *, expected_tip: str | None = None
) -> Result[Node]:
    return _run(directory, lambda registry: registry.edit(name, None), expected_tip)


def get_node_snapshot(directory: str | Path = ".") -> Result[NodeSnapshot]:
    """Capture the displayed endpoints and write precondition from one metadata revision."""
    return _run(directory, lambda registry: NodeSnapshot(registry.parent, registry.nodes))


def configure_ipfs(name: str, directory: str | Path = ".") -> Result[str]:
    """Enroll an initialized repository in an existing shared index."""

    def configure(registry: _Registry) -> str:
        if not name.isascii() or not name.isalnum():
            _reject(FailureReason.INVALID_ARGUMENT, "Expected an IPNS key ID")
        if registry.index_name == name:
            return name
        if IPFS_NODE in registry.entries:
            _reject(FailureReason.ID_CONFLICT, "Reserved node already exists")
        policy.require(
            policy.RegisterNode(name="nodes.add", url=f"ipns://{name}"),
            registry.repo,
            registry.parent,
        )
        registry.entries[IPFS_NODE] = _write_tree(
            registry.repo, {IPFS_INDEX: _blob(registry.repo, name)}
        )
        registry.save(f"configure shared IPNS index {name}")
        return name

    return _run(directory, configure)


def ipfs_index(directory: str | Path) -> Result[str | None]:
    return _run(directory, lambda registry: registry.index_name)
