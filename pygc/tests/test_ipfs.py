"""Exercise publication with independent Git reads and optional isolated Kubo nodes."""

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from git import Repo
from policy_setup import grant_writes
from test_initialization import git, isolated_git_config, repo  # noqa: F401
from typer.testing import CliRunner

from pygc import FailureReason, Success, add_node, configure_ipfs, initialize_gc, list_nodes
from pygc.cli import app
from pygc.library.constants import GC_BRANCH
from pygc.library.ipfs import Replica, _advance, _snapshot
from pygc.library.metadata import _Problem
from pygc.web import create_app


@pytest.mark.parametrize("stale_discovery", [False, True])
def test_web_falls_back_without_daemon(repo, stale_discovery, monkeypatch, caplog):  # noqa: F811
    # Drive CLI completion and the actual app factory against an enrolled working repository.
    monkeypatch.chdir(repo)
    initialize_gc(repo)
    grant_writes(repo)
    assert configure_ipfs("k51test", repo) == Success("k51test")
    if stale_discovery:
        # A replica and its discovery record survive, but no daemon serves this address.
        replica = repo / ".git/gc-ipfs.git"
        replica.mkdir()
        (replica / "rpc.json").write_text('[0, "stale"]')

    def serve(*args, **kwargs):
        with TestClient(
            create_app(), base_url="http://localhost", client=("127.0.0.1", 12345)
        ) as client:
            result = client.post(
                "/api/rpc", json={"jsonrpc": "2.0", "id": 1, "method": "repo.get"}
            ).json()["result"]
            assert not result["bare"]
            # With zero Git peers ordinary finalization records no majority.
            assert client.post("/api/finalization").status_code == 202
            for _ in range(100):
                state = client.get("/api/finalization").json()["state"]
                if state != "running":
                    break
                time.sleep(0.01)
            assert state == "not_finalized"

    monkeypatch.setattr("pygc.cli.uvicorn.run", serve)
    with caplog.at_level("INFO", logger="uvicorn.error"):
        result = CliRunner().invoke(app, ["web", "--repo-dir", str(repo)])
    assert result.exit_code == 0, result.exception
    assert f"Using non-IPFS mode for {repo}" in caplog.text


def test_snapshot_excludes_private_objects(repo, tmp_path):  # noqa: F811
    # A packed source may contain both versions. The export must omit the later object.
    git(repo, "commit", "--allow-empty", "-m", "published")
    public = git(repo, "rev-parse", "HEAD")
    git(repo, "commit", "--allow-empty", "-m", "private")
    private = git(repo, "rev-parse", "HEAD")
    git(repo, "gc")
    target = tmp_path / "export"
    with Repo(repo) as source:
        _snapshot(source, {"topic/one": public}, target)
    assert git(target, "rev-parse", "refs/heads/topic/one") == public
    assert public in (target / "info/refs").read_text()
    assert subprocess.run(["git", "-C", target, "cat-file", "-e", private]).returncode != 0


def test_enrollment(repo):  # noqa: F811
    # Enrollment is idempotent and excludes the reserved transport from Git peers.
    initialize_gc(repo)
    grant_writes(repo)
    assert add_node("__ipfs__", "old", repo).reason == FailureReason.INVALID_ARGUMENT
    runner = CliRunner()
    directory = ["--repo-dir", str(repo)]
    assert runner.invoke(app, ["ipfs", "init", "k51test", *directory]).exit_code == 0
    assert git(repo, "show", f"{GC_BRANCH}:{GC_BRANCH}/nodes/__ipfs__/change-index") == "k51test"
    tip = git(repo, "rev-parse", GC_BRANCH)
    # Both spellings can retry enrollment. An invalid name must also preserve the tip.
    for command in ("init", "enable"):
        assert runner.invoke(app, ["ipfs", command, "k51test", *directory]).exit_code == 0
    assert runner.invoke(app, ["ipfs", "init", "bad/name", *directory]).exit_code != 0
    assert git(repo, "rev-parse", GC_BRANCH) == tip
    assert list_nodes(repo) == Success([])


@pytest.mark.parametrize("raw_name", [b"/ipns/bad", b"bad\nname\xff", b""])
def test_daemon_reports_invalid_ipns_name(repo, raw_name, monkeypatch):  # noqa: F811
    # Commit malformed metadata directly so startup exercises the reader before contacting Kubo.
    monkeypatch.chdir(repo)
    initialize_gc(repo)
    git(repo, "switch", GC_BRANCH)
    record = repo / GC_BRANCH / "nodes" / "__ipfs__" / "change-index"
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_bytes(raw_name)
    git(repo, "add", str(record))
    git(repo, "commit", "-m", "Record malformed IPNS name")
    result = CliRunner().invoke(
        app,
        [
            "ipfs",
            "daemon",
            "--repo-dir",
            str(repo),
            "--ipfs-gateway",
            "http://localhost",
            "--ipns-key",
            "group",
        ],
    )
    assert result.exit_code == 1
    assert result.stderr.strip() == f"invalid_metadata: Invalid IPNS name: {raw_name!r}"


@pytest.mark.parametrize(
    ("listing", "detail"),
    [
        (
            {"Name": "group", "Id": "k51other"},
            "has public ID 'k51other', but the configured IPNS name is 'k51test'",
        ),
        (
            {"Name": "other", "Id": "k51test"},
            "was not found in the local keystore (configured IPNS name 'k51test')",
        ),
    ],
)
def test_daemon_reports_key_selection_failure(repo, monkeypatch, listing, detail):  # noqa: F811
    # A different public ID and a missing alias require distinct startup diagnostics.
    monkeypatch.chdir(repo)
    initialize_gc(repo)
    grant_writes(repo)
    assert configure_ipfs("k51test", repo) == Success("k51test")
    monkeypatch.setattr("pygc.library.ipfs._kubo", lambda *args: json.dumps({"Keys": [listing]}))
    result = CliRunner().invoke(
        app, ["ipfs", "daemon", "--ipfs-gateway", "http://localhost", "--ipns-key", "group"]
    )
    assert result.exit_code == 1
    assert result.stderr.strip() == f"unexpected_error: Kubo key alias 'group' {detail}"


def test_inspect_without_daemon(repo):  # noqa: F811
    # Inspection targets the requested repository and reports missing discovery on stderr.
    result = CliRunner().invoke(app, ["ipfs", "change-index", "inspect", "--repo-dir", str(repo)])
    assert result.exit_code == 1
    assert "daemon_unavailable" in result.stderr
    assert result.stdout == ""


def test_reconciliation_conflict(repo, tmp_path):  # noqa: F811
    # Divergent edits preserve the previous bare tip and the developer's checkout.
    tracked = repo / "tracked"
    for branch in ("base", "left", "right"):
        if branch != "base":
            git(repo, "switch", "-c", branch, "main")
        tracked.write_text(branch)
        git(repo, "add", "tracked")
        git(repo, "commit", "-m", branch)
    with Repo.clone_from(repo, tmp_path / "bare", bare=True) as bare:
        left = bare.commit("left").hexsha
        with pytest.raises(_Problem, match="Conflict"):
            _advance(bare, "left", bare.commit("right").hexsha)
        assert bare.commit("left").hexsha == left
        assert tracked.read_text() == "right"


@contextmanager
def kubo_node(path):
    # The Kubo test profile has empty bootstrap and random loopback-only listeners.
    env = {**os.environ, "IPFS_PATH": str(path)}

    def command(*args):
        return subprocess.check_output(["ipfs", *args], env=env, text=True, timeout=90).strip()

    command("init", "--profile=test")
    logfile = path / "daemon.log"
    with logfile.open("w") as stream:
        proc = subprocess.Popen(
            ["ipfs", "daemon", "--routing=dhtserver"],
            env=env,
            stdout=stream,
            stderr=subprocess.STDOUT,
        )
    try:
        for _ in range(200):
            logs = logfile.read_text()
            if "Daemon is ready" in logs:
                break
            assert proc.poll() is None, logs
            time.sleep(0.05)
        gateway = re.search(r"Gateway server listening on /ip4/127.0.0.1/tcp/(\d+)", logs)
        assert gateway, logs
        yield command, "http://127.0.0.1:" + gateway[1]
    finally:
        proc.terminate()
        proc.wait(timeout=15)


@contextmanager
def gc_daemon(command, worktree, gateway):
    args = [
        command,
        "ipfs",
        "daemon",
        "--ipfs-gateway",
        gateway,
        "--ipns-key",
        "group",
        "--repo-dir",
        str(worktree),
    ]
    discovery = worktree / ".git" / "gc-ipfs.git" / "rpc.json"
    proc = subprocess.Popen(args)
    try:
        for _ in range(200):
            assert proc.poll() is None
            if discovery.exists():
                break
            time.sleep(0.05)
        assert discovery.is_file()
        # Discovery stays private to Git and creates no address file in the working tree.
        assert not (worktree / "__git-centric__" / "ipfs-daemon-address").exists()
        yield args
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT)
        proc.wait(timeout=30)
        assert not discovery.exists()


@pytest.mark.skipif(not os.environ.get("GC_TEST_KUBO"), reason="set GC_TEST_KUBO with ipfs on PATH")
def test_two_kubo_peers(repo, tmp_path, monkeypatch):  # noqa: F811
    # Two independent peer IDs share only the IPNS signing key. Check stock Git
    # through the receiving gateway and reopen both bare repos between operations.
    assert shutil.which("ipfs")
    first, second = tmp_path / "kubo1", tmp_path / "kubo2"
    monkeypatch.chdir(repo)
    with ExitStack() as stack:
        one, gateway1 = stack.enter_context(kubo_node(first))
        two, gateway2 = stack.enter_context(kubo_node(second))
        two("swarm", "connect", json.loads(one("id"))["Addresses"][0])
        key = one("key", "gen", "group")
        # A longer alias makes Kubo pad the preceding group row in its text output.
        one("key", "gen", "group-bootstrap")
        secret = tmp_path / "group.key"
        one("key", "export", "group", "-o", str(secret))
        two("key", "import", "group", str(secret))
        empty = tmp_path / "index"
        empty.mkdir()
        one("name", "publish", "--key=group", "/ipfs/" + one("add", "-Qr", str(empty)))
        git(repo, "commit", "--allow-empty", "-m", "published")
        advertised = git(repo, "rev-parse", "HEAD")
        initialize_gc(repo)
        grant_writes(repo)
        command = str(Path(sys.executable).with_name("gc"))

        def gc(*args):
            return subprocess.check_output([command, *args, "--repo-dir", str(repo)], text=True)

        gc("ipfs", "init", key)
        remote = repo / ".git" / "gc-ipfs.git"
        receiver = tmp_path / "receiver"
        bare2 = stack.enter_context(Repo.init(receiver, bare=True))

        monkeypatch.setenv("IPFS_PATH", str(first))
        with gc_daemon(command, repo, gateway1) as args:
            # A second writer cannot replace the discovery record.
            second_daemon = subprocess.run(args, capture_output=True, text=True)
            assert second_daemon.returncode == 1 and "already running" in second_daemon.stderr
            # Inspect the empty index, then compare its files to the actual publication.
            assert json.loads(gc("ipfs", "change-index", "inspect")) == {}
            published = json.loads(gc("ipfs", "publish-branch", "main"))
            peer = json.loads(one("id"))["ID"]
            files = json.loads(gc("ipfs", "change-index", "inspect"))
            assert files[peer]["CID"] == published["cid"]
            assert files[peer]["branches"]["main"]["history"] == advertised
            assert files[peer]["address"].splitlines()
            git(repo, "commit", "--allow-empty", "-m", "private")
            private = git(repo, "rev-parse", "HEAD")
            old_metadata = git(remote, "rev-parse", GC_BRANCH)
            gc("issue", "new", "deferred", "--do-not-finalize")
            assert git(remote, "rev-parse", GC_BRANCH) == old_metadata
            gc("issue", "new", "publish metadata")
            assert git(remote, "rev-parse", GC_BRANCH) == git(repo, "rev-parse", GC_BRANCH)
            # A web mutation lands only in the bare repo. Its subsequent
            # finalization must publish that version even with a stale checkout.
            with TestClient(
                create_app(directory=repo), base_url="http://localhost", client=("127.0.0.1", 38123)
            ) as client:
                result = client.post(
                    "/api/rpc",
                    json={
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "issues.create",
                        "params": {"title": "from web"},
                    },
                )
                assert "result" in result.json(), result.json()
                assert client.post("/api/finalization").status_code == 202
            assert git(remote, "rev-parse", GC_BRANCH) != git(repo, "rev-parse", GC_BRANCH)
            assert git(remote, "rev-parse", "refs/gc-ipfs/published/" + GC_BRANCH) == git(
                remote, "rev-parse", GC_BRANCH
            )
            snapshot = json.loads(gc("ipfs", "publish-branch", GC_BRANCH))
        assert git(remote, "rev-parse", "main") == advertised
        # Direct fetch bypasses the daemon and tests Kubo's actual static gateway.
        git(receiver, "fetch", f"{gateway2}/ipfs/{snapshot['cid']}", "main")
        assert git(receiver, "rev-parse", "FETCH_HEAD") == advertised
        monkeypatch.setenv("IPFS_PATH", str(second))
        Replica(bare2, bare2, key, gateway2, "group").poll()
        assert git(receiver, "rev-parse", "refs/heads/main") == advertised
        monkeypatch.setenv("IPFS_PATH", str(first))
        with gc_daemon(command, repo, gateway1):
            gc("ipfs", "publish-branch", "main")
        monkeypatch.setenv("IPFS_PATH", str(second))
        with Repo(receiver) as reopened:
            Replica(reopened, reopened, key, gateway2, "group").poll()
        assert git(receiver, "rev-parse", "refs/heads/main") == private

        # The other signer now adds its own slashed branch to the same index.
        # The first daemon is offline until restart. Its checkout stays private.
        git(receiver, "branch", "topic/history", private)
        Replica(bare2, bare2, key, gateway2, "group").publish("topic/history", True)
        monkeypatch.setenv("IPFS_PATH", str(first))
        with gc_daemon(command, repo, gateway1):
            for _ in range(100):
                found = subprocess.run(
                    ["git", "-C", remote, "rev-parse", "--verify", "refs/heads/topic/history"],
                    capture_output=True,
                    text=True,
                )
                if found.returncode == 0:
                    break
                time.sleep(0.1)
            # An encoded slash stays inside the branch directory name in JSON.
            index = json.loads(gc("ipfs", "change-index", "inspect"))
            peer2 = json.loads(two("id"))["ID"]
            assert index[peer2]["branches"]["topic%2Fhistory"]["history"] == private
            assert found.stdout.strip() == private
            assert git(repo, "branch", "--list", "topic/history") == ""
            git(repo, "fetch", str(remote), "topic/history")
            assert git(repo, "rev-parse", "FETCH_HEAD") == private
            # Return the signing turn to the first node. Its publication must
            # retain the second node's entry after the handoff.
            git(repo, "branch", "round-trip", private)
            gc("ipfs", "publish-branch", "round-trip")
        monkeypatch.setenv("IPFS_PATH", str(second))
        Replica(bare2, bare2, key, gateway2, "group").poll()
        assert git(receiver, "rev-parse", "refs/heads/round-trip") == private


def test_interrupted_publication_replays_pinned_tip(repo, tmp_path, monkeypatch):  # noqa: F811
    # Fail after snapshot and index upload. Replay uses the original queued tip
    # even after a developer commits again and the daemon reopens its bare repo.
    from pygc.library import ipfs

    git(repo, "commit", "--allow-empty", "-m", "requested")
    expected = git(repo, "rev-parse", "HEAD")
    attempts = []

    def kubo(*args):
        if args[:2] == ("key", "list"):
            return '{"Keys":[{"Id":"k51test","Name":"group"}]}'
        if args == ("id",):
            return '{"ID":"peerA","Addresses":[]}'
        if args[:2] == ("name", "resolve"):
            return "/ipfs/empty"
        if args[0] == "get":
            Path(args[2]).mkdir()
            return ""
        if args[0] == "add":
            return "snapshot" if Path(args[-1]).name == "repo.git" else "index"
        assert args[:2] == ("name", "publish")
        attempts.append(args)
        if len(attempts) == 1:
            raise OSError("IPNS unavailable")
        return ""

    monkeypatch.setattr(ipfs, "_kubo", kubo)
    path = tmp_path / "bare"
    with Repo(repo) as working, Repo.clone_from(repo, path, bare=True) as bare:
        replica = Replica(working, bare, "k51test", "http://localhost:8080", "group")
        with pytest.raises(OSError, match="IPNS unavailable"):
            replica.publish("main", False)
        assert replica.pending.is_file()
    git(repo, "commit", "--allow-empty", "-m", "later private commit")
    with Repo(repo) as working, Repo(path) as reopened:
        replica = Replica(working, reopened, "k51test", "http://localhost:8080", "group")
        replica.poll()
        assert not replica.pending.exists()
        assert git(path, "rev-parse", "refs/gc-ipfs/published/main") == expected
        assert len(attempts) == 2


def test_clean_merge_and_concurrent_writer(repo, tmp_path, monkeypatch):  # noqa: F811
    # Clean divergence combines both trees and records both parents. If the ref
    # advances after tree computation, compare-and-swap preserves the winner.
    from git.exc import GitCommandError

    from pygc.library import consensus

    git(repo, "commit", "--allow-empty", "-m", "base")
    for branch in ("left", "right"):
        git(repo, "switch", "-c", branch, "main")
        (repo / branch).write_text(branch)
        git(repo, "add", branch)
        git(repo, "commit", "-m", branch)
    path = tmp_path / "bare"
    with Repo.clone_from(repo, path, bare=True) as bare:
        left, right = (git(path, "rev-parse", branch) for branch in ("left", "right"))
        tip, merged = _advance(bare, "left", right, "peerB")
        assert merged and git(path, "show", "-s", "--format=%P", tip) == f"{left} {right}"
        assert git(path, "ls-tree", "--name-only", tip).splitlines() == ["left", "right"]
        git(path, "branch", "race", left)
        publish = consensus.publish_commit

        def race(repository, commit, parent, *, branch_ref):
            git(path, "update-ref", branch_ref, tip, parent)
            publish(repository, commit, parent, branch_ref=branch_ref)

        monkeypatch.setattr(consensus, "publish_commit", race)
        with pytest.raises(GitCommandError):
            _advance(bare, "race", right, "peerB")
        assert git(path, "rev-parse", "race") == tip


def test_malformed_index_and_missing_daemon(repo, tmp_path):  # noqa: F811
    # Invalid records fail before any reconciliation. A missing daemon has a
    # distinct error, and an explicit retry cannot alter the working branch.
    from pygc import finalize
    from pygc.library.ipfs import _records

    index = tmp_path / "index"
    node = index / "peer"
    branch = node / "branches" / "topic%2Fone"
    branch.mkdir(parents=True)
    (node / "CID").write_text("cid")
    (node / "address").write_text("")
    (branch / "history").write_text("bad")
    with pytest.raises(ValueError, match="object ID"):
        list(_records(index))
    initialize_gc(repo)
    grant_writes(repo)
    configure_ipfs("k51test", repo)
    saved = git(repo, "rev-parse", GC_BRANCH)
    assert finalize(repo).reason == FailureReason.DAEMON_UNAVAILABLE
    assert git(repo, "rev-parse", GC_BRANCH) == saved
