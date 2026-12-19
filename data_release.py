#!/usr/bin/env python
"""
Get the built databases from a release instead of rebuilding them.

The source CSVs are not in the repository, so a fresh clone cannot run the
builds. Each published build is a gzipped DuckDB file attached to a GitHub
release. db/MANIFEST.json, which is committed, names that release and the
sha256 of every file in it, and nothing is kept that does not match.

    python data_release.py            v2: what the dashboard and the agent read
    python data_release.py v3         one build
    python data_release.py all        v0 to v3: enough to rebuild v2 and v3

A build already in db/ is never replaced, so a local rebuild is safe. Delete
the file to fetch the published one again.

Maintainers publish a new set with:

    python data_release.py --package data-2026-12-19
    gh release create data-2026-12-19 dist/*.gz --title ... --notes ...

--package gzips db/facilities_v*.duckdb into dist/ and rewrites the manifest.
Commit the manifest with the release.
"""

import gzip
import hashlib
import json
import os
import shutil
import sys
import tempfile
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
DB_DIR = os.path.join(ROOT, "db")
DIST_DIR = os.path.join(ROOT, "dist")
MANIFEST_NAME = "MANIFEST.json"
REPO = "ankit-raj78/nha-healthcare-dashboard"
BUILDS = ("v0", "v1", "v2", "v3")
# What each build is for, so the manifest says why someone would download it.
PURPOSE = {
    "v0": "every source record, harmonized; the input to every later build",
    "v1": "v1 facilities; v2 takes its facility ids from it",
    "v2": "the current facility list: what the map, the agent and the dashboard read",
    "v3": "v2 with the public tiers matched across sources; built beside v2, not current",
}
_CHUNK = 1 << 20


def _file(name):
    return f"facilities_{name}.duckdb"


def load_manifest(db_dir=DB_DIR):
    with open(os.path.join(db_dir, MANIFEST_NAME), encoding="utf-8") as fh:
        return json.load(fh)


def asset_url(manifest, asset):
    """Where a release file is downloaded from. FACILITY_DATA_URL overrides it."""
    base = os.environ.get("FACILITY_DATA_URL") or (
        f"https://github.com/{manifest['repo']}/releases/download/{manifest['tag']}"
    )
    return f"{base.rstrip('/')}/{asset}"


def _entry(name, manifest):
    if name not in BUILDS:
        raise ValueError(f"unknown build {name!r}: use one of {', '.join(BUILDS)}")
    entry = manifest["builds"].get(name)
    if entry is None:
        raise ValueError(f"{name} is not in release {manifest['tag']}")
    return entry


def fetch(name, manifest, db_dir=DB_DIR, base_url=None):
    """Download one build, unpack it, and keep it only if its checksum matches."""
    entry = _entry(name, manifest)
    os.makedirs(db_dir, exist_ok=True)
    target = os.path.join(db_dir, _file(name))
    url = (
        f"{base_url.rstrip('/')}/{entry['asset']}"
        if base_url
        else asset_url(manifest, entry["asset"])
    )
    fd, part = tempfile.mkstemp(dir=db_dir, prefix=f".{_file(name)}.", suffix=".part")
    os.close(fd)
    try:
        digest = hashlib.sha256()
        with urllib.request.urlopen(url, timeout=120) as response, open(
            part, "wb"
        ) as out, gzip.GzipFile(fileobj=response) as unpacked:
            while chunk := unpacked.read(_CHUNK):
                digest.update(chunk)
                out.write(chunk)
        if digest.hexdigest() != entry["sha256"]:
            raise ValueError(
                f"{name}: the download does not match the manifest's checksum. "
                "The release and db/MANIFEST.json are out of step; nothing was kept."
            )
        os.chmod(part, 0o644)  # mkstemp makes it owner-only
        os.replace(part, target)
    finally:
        if os.path.exists(part):
            os.remove(part)
    return target


def ensure(names=("v2",), manifest=None, db_dir=DB_DIR, base_url=None):
    """Fetch each named build that is not already on disk. Returns what was fetched."""
    manifest = manifest if manifest is not None else load_manifest(db_dir)
    missing = []
    for name in names:
        if name not in BUILDS:
            raise ValueError(f"unknown build {name!r}: use one of {', '.join(BUILDS)}")
        if not os.path.exists(os.path.join(db_dir, _file(name))):
            _entry(name, manifest)
            missing.append(name)
    return [fetch(n, manifest, db_dir=db_dir, base_url=base_url) for n in missing]


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while chunk := fh.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def package(names, db_dir=DB_DIR, out_dir=DIST_DIR, tag=None, repo=REPO):
    """Gzip the named builds into out_dir and write the manifest that describes them."""
    os.makedirs(out_dir, exist_ok=True)
    builds = {}
    for name in names:
        source = os.path.join(db_dir, _file(name))
        asset = _file(name) + ".gz"
        packed = os.path.join(out_dir, asset)
        with open(source, "rb") as src, open(packed, "wb") as raw:
            # mtime=0 and no file name: the same build always gives the same archive.
            with gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as gz:
                shutil.copyfileobj(src, gz, _CHUNK)
        builds[name] = {
            "file": _file(name),
            "asset": asset,
            "purpose": PURPOSE.get(name, ""),
            "bytes": os.path.getsize(source),
            "sha256": _sha256(source),
            "gz_bytes": os.path.getsize(packed),
            "gz_sha256": _sha256(packed),
        }
    manifest = {"repo": repo, "tag": tag, "builds": builds}
    with open(os.path.join(db_dir, MANIFEST_NAME), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)
        fh.write("\n")
    return manifest


def main(argv):
    if argv[:1] == ["--package"]:
        if len(argv) < 2:
            sys.exit("usage: data_release.py --package <tag> [v0 v1 v2 v3]")
        names = argv[2:] or [
            n for n in BUILDS if os.path.exists(os.path.join(DB_DIR, _file(n)))
        ]
        manifest = package(names, tag=argv[1])
        for name, entry in manifest["builds"].items():
            print(
                f"  {name}  {entry['bytes'] / 1e6:6.1f} MB -> "
                f"{entry['gz_bytes'] / 1e6:5.1f} MB  dist/{entry['asset']}"
            )
        print(f"wrote db/{MANIFEST_NAME}. Publish with:")
        print(
            f"  gh release create {argv[1]} dist/*.gz --title 'Facility database {argv[1]}'"
        )
        return
    names = list(BUILDS) if argv == ["all"] else (argv or ["v2"])
    try:
        manifest = load_manifest()
    except FileNotFoundError:
        sys.exit(f"no db/{MANIFEST_NAME}: no release has been published yet.")
    present = [n for n in names if os.path.exists(os.path.join(DB_DIR, _file(n)))]
    for path in ensure(names, manifest):
        print(f"  fetched {os.path.relpath(path, ROOT)}")
    for name in present:
        print(f"  db/{_file(name)} is already here; left as it is")


if __name__ == "__main__":
    main(sys.argv[1:])
