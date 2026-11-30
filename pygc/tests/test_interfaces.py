from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from pygc import greet
from pygc.cli import app
from pygc.web import create_app

client = TestClient(create_app())
runner = CliRunner()


def test_library_greeting_and_removed_cli() -> None:
    # The library/RPC demo remains available, but its removed CLI command is rejected.
    assert greet(" Ada ") == "Hello, Ada!"
    result = runner.invoke(app, ["greet", "Ada"])
    assert result.exit_code == 2
    assert "No such command" in result.stderr
    with pytest.raises(ValueError):
        greet(" ")


def test_help_and_web(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    # Both help spellings must list commands; web options must be forwarded to Uvicorn.
    for args in (["help"], ["--help"]):
        result = runner.invoke(app, args)
        assert result.exit_code == 0
        assert "greet" not in result.stdout and "web" in result.stdout
    # Mock the launcher so this checks CLI wiring without starting a blocking server.
    with patch("pygc.cli.uvicorn.run") as run:
        assert runner.invoke(app, ["web", "--port", "9000", "--reload"]).exit_code == 0
        run.assert_called_once_with(
            "pygc.web:create_app", factory=True, host="127.0.0.1", port=9000, reload=True
        )


@pytest.mark.parametrize("params", [{"name": "Ada"}, ["Ada"], {}])
def test_rpc_success(params: object) -> None:
    # Named params, positional params, and defaults must return the expected result with the same
    # ID.
    response = client.post(
        "/api/rpc", json={"jsonrpc": "2.0", "method": "greet", "params": params, "id": 1}
    )
    assert response.json() == {
        "jsonrpc": "2.0",
        "result": greet("world" if params == {} else "Ada"),
        "id": 1,
    }


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        # Unknown method: -32601 (Method not found).
        ({"jsonrpc": "2.0", "method": "missing", "id": 1}, -32601),
        # Wrong type, unexpected argument, or blank name: -32602 (Invalid params).
        ({"jsonrpc": "2.0", "method": "greet", "params": {"name": 1}, "id": 1}, -32602),
        ({"jsonrpc": "2.0", "method": "greet", "params": {"extra": 1}, "id": 1}, -32602),
        ({"jsonrpc": "2.0", "method": "greet", "params": [" "], "id": 1}, -32602),
        # Boolean IDs, null params, empty batches, and scalars: -32600 (Invalid Request).
        ({"jsonrpc": "2.0", "method": "greet", "id": True}, -32600),
        ({"jsonrpc": "2.0", "method": "greet", "params": None, "id": 1}, -32600),
        ([], -32600),
        (42, -32600),
    ],
)
def test_rpc_errors(payload: object, code: int) -> None:
    # Invalid methods, arguments, and request envelopes must map to their JSON-RPC error codes.
    assert client.post("/api/rpc", json=payload).json()["error"]["code"] == code


def test_parse_error() -> None:
    # Malformed JSON must produce a parse error, distinct from an invalid JSON-RPC request.
    assert client.post("/api/rpc", content="{").json()["error"]["code"] == -32700


def test_notifications_and_batches() -> None:
    # Notifications get no response body; mixed batches return only calls and invalid-request
    # errors.
    notification = {"jsonrpc": "2.0", "method": "greet"}
    # Even an unknown method stays silent when the valid request omits its ID.
    for payload in (notification, [notification], {**notification, "method": "missing"}):
        response = client.post("/api/rpc", json=payload)
        assert response.status_code == 204
        assert response.content == b""
    # Keep the ordinary call and malformed scalar error, but omit the notification.
    response = client.post("/api/rpc", json=[notification, {**notification, "id": "a"}, 1])
    assert response.json() == [
        {"jsonrpc": "2.0", "result": greet(), "id": "a"},
        {"jsonrpc": "2.0", "error": {"code": -32600, "message": "Invalid Request"}, "id": None},
    ]


def test_internal_error_is_not_leaked() -> None:
    # An unexpected library exception must become a generic error without exposing exception
    # details.
    with patch.dict("pygc.rpc.METHODS", {"greet": lambda: 1 / 0}):
        response = TestClient(create_app()).post(
            "/api/rpc", json={"jsonrpc": "2.0", "method": "greet", "id": 1}
        )
    assert response.json()["error"] == {"code": -32603, "message": "Internal error"}


def test_frontend_hosting(tmp_path) -> None:
    # Serve build instructions when assets are missing and the built index when present; retain
    # 404s.
    missing = TestClient(create_app(tmp_path))
    assert "npm run build" in missing.get("/").text
    (tmp_path / "index.html").write_text("<h1>SPA</h1>")
    built = TestClient(create_app(tmp_path))
    assert built.get("/").text == "<h1>SPA</h1>"
    assert built.get("/api/missing").status_code == 404
    assert built.get("/missing.js").status_code == 404


def test_repository_context_is_scoped(tmp_path) -> None:
    # Independent application factories bind different paths. Even in a batch,
    # clients cannot redirect inspection to another directory.
    from git import Repo

    path = tmp_path / "one"
    Repo.init(path, initial_branch="trunk").close()
    first = TestClient(create_app(directory=path))
    second = TestClient(create_app(directory=tmp_path / "missing"))
    call = {"jsonrpc": "2.0", "method": "repo.get", "id": 1}
    assert first.post("/api/rpc", json=call).json()["result"] == {
        "name": "one",
        "branch": "trunk",
        "head": None,
        "bare": False,
        "initialized": False,
        "metadata_tip": None,
    }
    assert (
        second.post("/api/rpc", json=call).json()["error"]["data"]["reason"] == "not_a_repository"
    )
    batch = [{**call, "params": {"directory": str(path)}}]
    assert first.post("/api/rpc", json=batch).json()[0]["error"]["code"] == -32602


def test_reload_factory_inherits_selected_repo(tmp_path, monkeypatch) -> None:
    # The reload subprocess constructs its app using inherited environment.
    import os

    from git import Repo

    path = tmp_path / "selected"
    Repo.init(path, bare=True).close()
    monkeypatch.setenv("PYGC_WEB_REPO", "prior")
    with patch("pygc.cli.uvicorn.run") as run:

        def inspect_launch(*args, **kwargs):
            assert kwargs["reload"]
            assert os.environ["PYGC_WEB_REPO"] == str(path.resolve())
            result = (
                TestClient(create_app())
                .post("/api/rpc", json={"jsonrpc": "2.0", "method": "repo.get", "id": 1})
                .json()["result"]
            )
            assert result["name"] == "selected" and result["bare"]

        run.side_effect = inspect_launch
        assert runner.invoke(app, ["web", "--reload", "--repo-dir", str(path)]).exit_code == 0
    assert os.environ["PYGC_WEB_REPO"] == "prior"


def test_verbose_git_trace(tmp_path, monkeypatch) -> None:
    from git import Repo

    # An ordinary Git repository has no gc branch, so list also exercises failure cleanup.
    monkeypatch.chdir(tmp_path)
    Repo.init(tmp_path).close()
    quiet = runner.invoke(app, ["node", "list"])
    assert quiet.exit_code == 1
    for args in (["--verbose", "node", "list"], ["node", "list", "-v"]):
        traced = runner.invoke(app, args)
        assert traced.exit_code == quiet.exit_code
        assert traced.stdout == quiet.stdout
        assert "git " in traced.stderr and quiet.stderr in traced.stderr
    assert runner.invoke(app, ["node", "list"]).stderr == quiet.stderr
