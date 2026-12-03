"""Resolve completed Earth Engine Drive exports and consolidate immutable copies."""

import hashlib
import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from urllib.parse import parse_qs, urlsplit

from geoheat.acquisition.raster_export import manifest_grid, validate_export
from geoheat.acquisition.recovery import save_json
from geoheat.errors import ScientificValidationError

FIELDS = "id,name,mimeType,parents,sha256Checksum,createdTime,size,trashed"
FOLDER = "application/vnd.google-apps.folder"


def _destination_id(uri: str) -> str | None:
    url = urlsplit(uri)
    if url.scheme != "https" or url.hostname != "drive.google.com":
        return None
    match = re.search(r"/(?:folders|file/d)/([\w-]+)(?:/|$)", f"{url.path}/{url.fragment}")
    if match:
        return match[1]
    ids = parse_qs(url.query).get("id", [])
    return ids[0] if len(ids) == 1 and re.fullmatch(r"[\w-]+", ids[0]) else None


def _candidates(api: Any, filename: str, parent: str | None = None) -> Iterator[dict[str, Any]]:
    if not re.fullmatch(r"[\w.-]+", filename):
        raise ScientificValidationError("Unsafe export filename")
    query = f"trashed = false and name = '{filename}'"
    if parent:
        if not re.fullmatch(r"[\w-]+", parent):
            raise ScientificValidationError("Unsafe Drive folder ID")
        query += f" and '{parent}' in parents"
    page = None
    while True:
        response = (
            api.files()
            .list(
                q=query,
                fields=f"nextPageToken,files({FIELDS})",
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
                pageToken=page,
            )
            .execute()
        )
        yield from response.get("files", [])
        page = response.get("nextPageToken")
        if not page:
            return


def resolve(api: Any, item: dict[str, Any], binding: dict[str, str]) -> tuple[dict[str, Any], str]:
    filename = item["filename"]

    def lookup(file_id: str) -> dict[str, Any]:
        return dict(
            api.files()
            .get(
                fileId=file_id,
                fields=FIELDS,
                supportsAllDrives=True,
            )
            .execute()
        )

    if "file_id" in binding:
        selected = [(lookup(binding["file_id"]), "operator-confirmed Drive file ID")]
    else:
        direct: dict[str, dict[str, Any]] = {}
        folders = set()
        for uri in item.get("destination_uris", []):
            file_id = _destination_id(uri)
            if file_id:
                meta = lookup(file_id)
                if meta["mimeType"] == FOLDER:
                    folders.add(file_id)
                elif meta.get("name") == filename:
                    direct[file_id] = meta
        if direct:
            selected = [(meta, "Earth Engine destination file ID") for meta in direct.values()]
        else:
            pool = (
                {
                    meta["id"]: meta
                    for parent in folders
                    for meta in _candidates(api, filename, parent)
                }
                if folders
                else {}
            )
            if binding.get("sha256") or item.get("identity_token"):
                pool.update({meta["id"]: meta for meta in _candidates(api, filename)})
            if binding.get("sha256"):
                selected = [
                    (meta, "trusted SHA-256 and Drive metadata")
                    for meta in pool.values()
                    if meta.get("sha256Checksum", "").lower() == binding["sha256"].lower()
                ]
            elif item.get("identity_token") and item["identity_token"] in filename:
                request = item.get("request_id", "").replace("-", "")
                selected = [
                    (meta, "run- and request-specific export name")
                    for meta in pool.values()
                    if request and filename.endswith(f"_{request}.tif")
                ]
            else:
                selected = []
    selected = [
        (meta, basis)
        for meta, basis in selected
        if not meta.get("trashed")
        and meta.get("name") == filename
        and meta.get("mimeType") != FOLDER
    ]
    if len(selected) != 1:
        raise ScientificValidationError(
            f"Cannot uniquely identify {filename} for task {item['task_id']}. "
            "Supply a verified Drive file ID or SHA-256 keyed by task ID."
        )
    return selected[0]


def _download(api: Any, file_id: str, path: Path) -> None:
    from googleapiclient.http import MediaIoBaseDownload

    with path.open("xb") as stream:
        request = api.files().get_media(fileId=file_id, supportsAllDrives=True)
        download = MediaIoBaseDownload(stream, request)
        done = False
        while not done:
            _, done = download.next_chunk(num_retries=2)


def _sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def consolidate(
    manifest: Path, api: Any, directory: Path, *, bindings: dict[str, dict[str, str]] | None = None
) -> list[dict[str, Any]]:
    """Download by verified identity, preserve originals and record installed bytes."""
    run = json.loads(manifest.read_text(encoding="utf-8"))
    grid, extent = manifest_grid(run)
    directory.mkdir(parents=True, exist_ok=True)
    index = directory / "consolidation.json"
    prior = json.loads(index.read_text(encoding="utf-8")) if index.exists() else {}
    registered = {item.get("task_id") for item in run["exports"]}
    if prior.keys() - registered:
        raise ScientificValidationError("Consolidation directory belongs to a different run")
    results: list[dict[str, Any]] = []
    for item in run["exports"]:
        if item["status"].upper() != "COMPLETED":
            continue
        task_id = item["task_id"]
        name = item["filename"]
        if not re.fullmatch(r"[\w.-]+\.tif", name):
            raise ScientificValidationError("Unsafe export filename")
        destination = directory / name
        if task_id in prior:
            existing = prior[task_id]
            if (
                existing["filename"] != name
                or not destination.is_file()
                or (_sha256(destination) != existing["sha256"])
            ):
                raise ScientificValidationError(f"Consolidated file no longer matches {task_id}")
            results.append(existing)
            continue
        binding = (bindings or {}).get(task_id, {})
        meta, basis = resolve(api, item, binding)
        with TemporaryDirectory(dir=directory) as scratch:
            temporary = Path(scratch) / name
            _download(api, meta["id"], temporary)
            if meta.get("size") and temporary.stat().st_size != int(meta["size"]):
                raise ScientificValidationError(f"Drive size mismatch for {name}")
            digest = _sha256(temporary)
            for expected in (binding.get("sha256"), meta.get("sha256Checksum")):
                if expected and expected.lower() != digest:
                    raise ScientificValidationError(f"SHA-256 mismatch for {name}")
            validate_export(temporary, grid, extent, item["bands"], run["nodata"])
            if destination.exists():
                if not destination.is_file() or _sha256(destination) != digest:
                    raise ScientificValidationError(f"Refusing to overwrite {destination}")
            else:
                temporary.replace(destination)
            record = {
                "task_id": task_id,
                "data_kind": run.get("data_kind", "real"),
                "filename": name,
                "sha256": digest,
                "drive_file_id": meta["id"],
                "drive_parent_ids": meta.get("parents", []),
                "destination_uris": item.get("destination_uris", []),
                "identity_basis": basis,
                "recorded_at": datetime.now(UTC).isoformat(),
                "drive_created_at": meta.get("createdTime"),
            }
        prior[task_id] = record
        save_json(index, prior)
        results.append(record)
    return results
