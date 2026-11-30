"""Retrieve and validate a fixed historical ward resource without geometry repair."""

import json
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import urlopen

import geopandas as gpd

from geoheat.errors import ScientificValidationError

CATALOG = "https://ndp.ckan.civicdatalab.in"
PACKAGE = "bbmp-ward-information"
VINTAGE = 2015


def _open(url: str) -> Any:
    if urlsplit(url).scheme != "https":
        raise ScientificValidationError("Boundary downloads require an HTTPS source")
    try:
        response = urlopen(url, timeout=45)
    except (OSError, URLError) as error:
        raise ScientificValidationError(f"Cannot retrieve boundary source: {error}") from error
    if urlsplit(response.geturl()).scheme != "https":
        response.close()
        raise ScientificValidationError("The boundary source redirected away from HTTPS")
    return response


def catalog_metadata() -> dict[str, Any]:
    query = urlencode({"id": PACKAGE})
    with _open(f"{CATALOG}/api/3/action/package_show?{query}") as response:
        payload = json.load(response)
    if not isinstance(payload, dict) or payload.get("success") is not True:
        raise ScientificValidationError("The CKAN catalog returned no successful package metadata")
    result = payload.get("result")
    if not isinstance(result, dict) or result.get("name") != PACKAGE:
        raise ScientificValidationError("Unexpected CKAN package metadata")
    return result


def download_resource(metadata: dict[str, Any], resource_id: str, output: Path) -> str:
    resources = metadata.get("resources", [])
    matches = [item for item in resources if item.get("id") == resource_id]
    if len(matches) != 1 or not matches[0].get("url"):
        raise ScientificValidationError("Select a unique resource ID from the CKAN package")
    source: str = matches[0]["url"]
    with _open(source) as response:
        payload = response.read(64 * 1024 * 1024 + 1)
    if not payload or len(payload) > 64 * 1024 * 1024:
        raise ScientificValidationError("Boundary resource is empty or exceeds 64 MiB")
    with output.open("xb") as destination:
        destination.write(payload)
    return source


def validate_boundaries(path: Path, ward_id: str, expected_count: int) -> Any:
    """Require valid unique polygon features and an externally confirmed count."""
    try:
        source = f"zip://{path.resolve()}" if path.suffix.lower() == ".zip" else path
        wards = gpd.read_file(source)
    except (OSError, ValueError, RuntimeError) as error:
        raise ScientificValidationError(f"Cannot read ward geometry: {error}") from error
    if expected_count < 1 or len(wards) != expected_count:
        raise ScientificValidationError(f"Expected {expected_count} wards, got {len(wards)}")
    if wards.crs is None:
        raise ScientificValidationError("Ward input lacks a CRS")
    if ward_id not in wards.columns or wards[ward_id].isna().any():
        raise ScientificValidationError(f"Missing values or column for ward ID {ward_id}")
    identifiers = wards[ward_id].astype(str).str.strip()
    if (identifiers == "").any() or identifiers.duplicated().any():
        raise ScientificValidationError("Ward IDs must be nonempty and unique")
    geometry = wards.geometry
    if (
        geometry.isna().any()
        or geometry.is_empty.any()
        or not geometry.is_valid.all()
        or not geometry.geom_type.isin(["Polygon", "MultiPolygon"]).all()
    ):
        raise ScientificValidationError("Ward geometries must be nonempty valid polygons")
    bounds = wards.to_crs(4326).total_bounds
    if not (77 <= bounds[0] < bounds[2] <= 78 and 12 <= bounds[1] < bounds[3] <= 14):
        raise ScientificValidationError("Ward extents fall outside the Bengaluru sanity envelope")
    return wards


def comparison_geometry(wards: Any) -> dict[str, Any]:
    """Union the validated vintage into one fixed analysis footprint."""
    return dict(wards.to_crs(4326).geometry.union_all().__geo_interface__)
