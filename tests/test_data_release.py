"""Getting the built databases from a release instead of rebuilding them.

A fresh clone has no source CSVs, so it cannot run the builds. These tests serve
a packaged release from a local web server and download it the way a
contributor's machine or the hosted dashboard would.
"""

import functools
import hashlib
import http.server
import json
import os
import threading

import pytest

import data_release as D


def fake_build(db_dir, name="v2", size=200_000):
    """A stand-in database file: bytes that compress, with a known checksum."""
    os.makedirs(db_dir, exist_ok=True)
    path = os.path.join(db_dir, f"facilities_{name}.duckdb")
    with open(path, "wb") as fh:
        fh.write((b"facility " * (size // 9 + 1))[:size])
    return path


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


@pytest.fixture
def server(tmp_path):
    """A web server for the folder a release's files are uploaded from."""
    root = tmp_path / "release"
    root.mkdir()
    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=str(root)
    )
    handler.log_message = lambda *a, **k: None
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield root, f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


@pytest.fixture
def published(tmp_path, server):
    """v2 packaged into the release folder, and the manifest that describes it."""
    root, url = server
    original = fake_build(tmp_path / "maintainer")
    manifest = D.package(
        ["v2"],
        db_dir=str(tmp_path / "maintainer"),
        out_dir=str(root),
        tag="data-test",
        repo="owner/repo",
    )
    return original, manifest, url


def test_a_published_build_arrives_unpacked_and_identical(tmp_path, published):
    original, manifest, url = published
    path = D.fetch("v2", manifest, db_dir=str(tmp_path / "clone"), base_url=url)
    assert sha(path) == sha(original)


def test_a_download_that_does_not_match_the_manifest_is_refused(tmp_path, published):
    _, manifest, url = published
    manifest["builds"]["v2"]["sha256"] = "0" * 64
    clone = tmp_path / "clone"
    with pytest.raises(ValueError, match="checksum"):
        D.fetch("v2", manifest, db_dir=str(clone), base_url=url)
    assert not os.listdir(clone)  # neither the file nor a partial download


def test_a_build_already_on_disk_is_left_alone(tmp_path):
    clone = tmp_path / "clone"
    mine = fake_build(clone, size=10)  # a local rebuild, not the published one
    manifest = {"repo": "o/r", "tag": "t", "builds": {"v2": {"sha256": "x"}}}
    assert (
        D.ensure(["v2"], manifest, db_dir=str(clone), base_url="http://0.0.0.0:9") == []
    )
    assert os.path.getsize(mine) == 10


def test_ensure_downloads_only_what_is_missing(tmp_path, published):
    _, manifest, url = published
    clone = tmp_path / "clone"
    assert len(D.ensure(["v2"], manifest, db_dir=str(clone), base_url=url)) == 1
    assert D.ensure(["v2"], manifest, db_dir=str(clone), base_url=url) == []


def test_the_download_address_comes_from_the_manifest():
    manifest = {"repo": "owner/repo", "tag": "data-1", "builds": {}}
    assert D.asset_url(manifest, "facilities_v2.duckdb.gz") == (
        "https://github.com/owner/repo/releases/download/data-1/facilities_v2.duckdb.gz"
    )


def test_the_download_address_can_be_pointed_elsewhere(monkeypatch):
    monkeypatch.setenv("FACILITY_DATA_URL", "http://mirror.example/data/")
    manifest = {"repo": "owner/repo", "tag": "data-1", "builds": {}}
    assert D.asset_url(manifest, "a.gz") == "http://mirror.example/data/a.gz"


def test_package_records_what_a_download_is_checked_against(tmp_path):
    original = fake_build(tmp_path / "db")
    manifest = D.package(
        ["v2"],
        db_dir=str(tmp_path / "db"),
        out_dir=str(tmp_path / "out"),
        tag="data-1",
        repo="o/r",
    )
    entry = manifest["builds"]["v2"]
    assert entry["sha256"] == sha(original)
    assert entry["bytes"] == os.path.getsize(original)
    assert os.path.exists(tmp_path / "out" / entry["asset"])
    with open(tmp_path / "db" / "MANIFEST.json") as fh:
        assert json.load(fh) == manifest


def test_packaging_the_same_file_twice_gives_the_same_archive(tmp_path):
    fake_build(tmp_path / "db")
    a = D.package(["v2"], str(tmp_path / "db"), str(tmp_path / "a"), "t", "o/r")
    b = D.package(["v2"], str(tmp_path / "db"), str(tmp_path / "b"), "t", "o/r")
    assert a["builds"]["v2"]["gz_sha256"] == b["builds"]["v2"]["gz_sha256"]


def test_an_unknown_build_is_refused(tmp_path):
    with pytest.raises(ValueError, match="v9"):
        D.ensure(
            ["v9"], {"repo": "o/r", "tag": "t", "builds": {}}, db_dir=str(tmp_path)
        )


def test_a_build_the_release_does_not_have_says_so(tmp_path):
    manifest = {"repo": "o/r", "tag": "t", "builds": {}}
    with pytest.raises(ValueError, match="not in release t"):
        D.ensure(["v3"], manifest, db_dir=str(tmp_path))


def test_a_downloaded_build_is_readable_like_any_other_file(tmp_path, published):
    # A temporary file is created owner-only; a downloaded database must not be.
    _, manifest, url = published
    path = D.fetch("v2", manifest, db_dir=str(tmp_path / "clone"), base_url=url)
    assert os.stat(path).st_mode & 0o044 == 0o044
