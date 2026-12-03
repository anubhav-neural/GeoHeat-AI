"""Durable Earth Engine export plans and status reconciliation."""

import json
import os
import re
from functools import partial
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from uuid import uuid4

from geoheat.acquisition.requests import read_earth_engine
from geoheat.errors import EarthEngineError, ScientificValidationError

TERMINAL = {"COMPLETED", "FAILED", "CANCELLED"}
ACTIVE = {"READY", "RUNNING", "CANCEL_REQUESTED", "SUBMITTED", "SUBMITTING", "UNKNOWN"}


def save_json(path: Path, record: Any) -> None:
    payload = json.dumps(record, indent=2, allow_nan=False) + "\n"
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def plan_export(
    image: Any, run_token: str, year: int, layer: str, bands: list[str]
) -> dict[str, Any]:
    product = f"geoheat_{run_token}_{year}_{layer}"
    entry = {
        "year": year,
        "layer": layer,
        "bands": bands,
        "filename": product + ".tif",
        "identity_token": run_token,
        "recipe": json.loads(image.serialize()),
        "history": [],
    }
    _new_attempt(entry)
    return entry


def _new_attempt(item: dict[str, Any]) -> None:
    request = str(uuid4())
    item.update(request_id=request, task_id=None, status="PLANNED", destination_uris=[])
    base = item.get("product_filename", item["filename"])
    item["product_filename"] = base
    item["filename"] = f"{Path(base).stem}_{request.replace('-', '')}.tif"
    for key in ("error_message", "creation_timestamp_ms", "update_timestamp_ms"):
        item.pop(key, None)


def monitor(path: Path, ee: Any) -> dict[str, Any]:
    run: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    uncertain = [
        item
        for item in run["exports"]
        if item.get("status") == "SUBMITTING" and not item.get("task_id")
    ]
    if uncertain:
        operations = read_earth_engine(ee.data.listOperations, "reconcile export submission")
        for item in uncertain:
            prefix = Path(item["filename"]).stem
            matches = [
                candidate
                for candidate in operations
                if candidate.get("metadata", {}).get("description") == prefix
            ]
            if len(matches) > 1:
                raise EarthEngineError(f"Several operations match {prefix}; inspect Earth Engine.")
            if matches:
                item["task_id"] = matches[0]["name"].rsplit("/", 1)[-1]
                item["status"] = "SUBMITTED"
                save_json(path, run)
    for item in run["exports"]:
        task_id = item.get("task_id")
        if not task_id:
            continue
        records = read_earth_engine(partial(ee.data.getTaskStatus, task_id), f"task {task_id}")
        if len(records) != 1 or records[0].get("id") != task_id:
            raise EarthEngineError(f"Task status did not match {task_id}")
        record = records[0]
        state = record["state"].upper()
        if state not in TERMINAL | ACTIVE:
            raise EarthEngineError(f"Unrecognized task state for {task_id}: {state}")
        if state == "UNKNOWN" and str(item["status"]).upper() in TERMINAL:
            continue
        item["status"] = state
        for key in ("destination_uris", "creation_timestamp_ms", "update_timestamp_ms"):
            if key in record:
                item[key] = record[key]
        if not item.get("destination_uris") and isinstance(record.get("output_url"), str):
            item["destination_uris"] = [record["output_url"]]
        if "error_message" in record:
            item["error_message"] = record["error_message"]
        save_json(path, run)
    return run


def submit(path: Path, ee: Any, *, retry_failed: set[str] | None = None) -> dict[str, Any]:
    """Resume planned requests or explicitly retry selected confirmed failed task IDs."""
    run = monitor(path, ee)
    if retry_failed is not None:
        eligible = {
            item["task_id"]: item
            for item in run["exports"]
            if item["status"] == "FAILED" and "recipe" in item
        }
        if not retry_failed or retry_failed - eligible.keys():
            raise ScientificValidationError("Retry requires confirmed failed task IDs with recipes")
        selected = [eligible[task_id] for task_id in sorted(retry_failed)]
        for item in selected:
            item["history"].append(
                {key: value for key, value in item.items() if key not in {"history", "recipe"}}
            )
            _new_attempt(item)
        save_json(path, run)
    else:
        selected = [
            item
            for item in run["exports"]
            if item["status"] in {"PLANNED", "SUBMITTING"} and not item.get("task_id")
        ]
    if not selected:
        return run
    rectangle = ee.Geometry.Rectangle(
        run["extent"]["bounds"], proj=run["grid"]["crs"], geodesic=False
    )
    for item in selected:
        prefix = Path(item["filename"]).stem
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", prefix):
            raise ScientificValidationError("Unsafe export prefix")
        image = ee.Image(ee.deserializer.decode(item["recipe"]))
        task = ee.batch.Export.image.toDrive(
            image=image,
            description=prefix,
            fileNamePrefix=prefix,
            folder=run["drive_folder"],
            region=rectangle,
            crs=run["grid"]["crs"],
            crsTransform=run["grid"]["transform"],
            maxPixels=20_000_000,
            fileFormat="GeoTIFF",
            formatOptions={"cloudOptimized": True, "noData": run["nodata"]},
        )
        item["status"] = "SUBMITTING"
        save_json(path, run)
        try:
            operation = ee.data.exportImage(item["request_id"], task.config)
            task_id = operation["name"].rsplit("/", 1)[-1]
            if not task_id:
                raise ValueError("Missing task ID")
        except Exception:
            raise EarthEngineError(
                f"Submission outcome unknown for {prefix}. Resume using the saved request ID."
            ) from None
        item.update(task_id=task_id, status="SUBMITTED")
        save_json(path, run)
    return run
