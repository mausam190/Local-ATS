from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest

from app.connectors import LocalFolderConnector, ResumeItem, temporary_resume
from app.onedrive import GRAPH, GraphUnavailable, OneDriveConnector


def test_local_discovery_and_temporary_cleanup(tmp_path: Path) -> None:
    root = tmp_path / "source"
    nested = root / "unrelated folder"
    nested.mkdir(parents=True)
    document = nested / "generic-name.PDF"
    document.write_bytes(b"synthetic document")
    (root / "readme.txt").write_text("ignore")
    connector = LocalFolderConnector(root)
    discovery = connector.discover()
    assert discovery.complete_snapshot
    item, = discovery.items
    assert item.item_id == "unrelated folder/generic-name.PDF"
    with pytest.raises(RuntimeError, match="parse failed"), temporary_resume(connector, item) as path:
        assert path.read_bytes() == document.read_bytes()
        raise RuntimeError("parse failed")
    assert not path.exists()
    assert document.exists()


def test_local_cannot_open_outside_source(tmp_path: Path) -> None:
    root = tmp_path / "source"
    root.mkdir()
    (tmp_path / "private.pdf").write_bytes(b"private")
    connector = LocalFolderConnector(root)
    with (
        pytest.raises(ValueError, match="Invalid resume source path"),
        connector.open(ResumeItem("../private.pdf", "private.pdf", "1")),
    ):
        pytest.fail("Unexpected file access")


def test_graph_delta_tracks_latest_versions_and_deletions() -> None:
    base = f"{GRAPH}/drives/d/items/f/delta"

    def graph(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer synthetic-token"
        if str(request.url) == base:
            return httpx.Response(200, json={
                "value": [{"id": "a", "name": "a.pdf", "file": {}, "eTag": "1"}],
                "@odata.nextLink": base + "?page=2",
            })
        if str(request.url) == base + "?page=2":
            return httpx.Response(200, json={
                "value": [{"id": "a", "name": "a.pdf", "file": {}, "eTag": "2"}],
                "@odata.deltaLink": base + "?token=3",
            })
        assert str(request.url) == base + "?token=3"
        return httpx.Response(200, json={
            "value": [{"id": "a", "deleted": {}}],
            "@odata.deltaLink": base + "?token=4",
        })

    with httpx.Client(transport=httpx.MockTransport(graph)) as client:
        source = OneDriveConnector(client, lambda: "synthetic-token", "d", "f")
        first = source.discover()
        assert first.complete_snapshot and first.items[0].version == "2"
        incremental = source.discover(first.cursor)
        assert not incremental.complete_snapshot and incremental.items[0].deleted


def test_graph_rename_out_of_supported_formats() -> None:
    base = f"{GRAPH}/drives/d/items/f/delta"

    def graph(request: httpx.Request) -> httpx.Response:
        if str(request.url) == base:
            return httpx.Response(200, json={
                "value": [{"id": "a", "name": "resume.pdf", "file": {}}],
                "@odata.nextLink": base + "?page=2",
            })
        return httpx.Response(200, json={
            "value": [{"id": "a", "name": "archive.txt", "file": {}}],
            "@odata.deltaLink": base + "?cursor=1",
        })

    with httpx.Client(transport=httpx.MockTransport(graph)) as client:
        source = OneDriveConnector(client, lambda: "synthetic", "d", "f")
        snapshot = source.discover()
        assert snapshot.items == ()
        renamed, = source.discover(snapshot.cursor).items
        assert renamed.item_id == "a" and renamed.deleted


def test_graph_download_redirect_does_not_forward_bearer_token() -> None:
    def graph(request: httpx.Request) -> httpx.Response:
        if request.url.host == "graph.microsoft.com":
            assert "authorization" in request.headers
            return httpx.Response(302, headers={"Location": "https://download.example.test/file"})
        assert "authorization" not in request.headers
        return httpx.Response(200, content=b"synthetic content")

    with httpx.Client(transport=httpx.MockTransport(graph)) as client:
        source = OneDriveConnector(client, lambda: "synthetic-token", "d", "f")
        with source.open(ResumeItem("a", "a.pdf", "1")) as chunks:
            assert isinstance(chunks, Iterator)
            assert b"".join(chunks) == b"synthetic content"
        with pytest.raises(GraphUnavailable, match="pagination URL"):
            source.discover("https://unexpected.example.test/")
