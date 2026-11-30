import hashlib
import json
from pathlib import Path

import pytest

from geoheat.acquisition.boundaries import comparison_geometry, validate_boundaries
from geoheat.acquisition.evidence import cross_checks, preserve_csv, validate_csv
from geoheat.errors import ScientificValidationError


def _ward(ward_id: str, offset: float) -> dict[str, object]:
    x = 77.5 + offset
    return {
        "type": "Feature",
        "properties": {"ward": ward_id},
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[x, 12.9], [x + 0.01, 12.9], [x + 0.01, 13], [x, 12.9]]],
        },
    }


def test_synthetic_boundary_validation(tmp_path: Path) -> None:
    path = tmp_path / "synthetic.geojson"
    first, second = _ward("1", 0), _ward("2", 0.02)
    path.write_text(json.dumps({"type": "FeatureCollection", "features": [first, second]}))
    wards = validate_boundaries(path, "ward", 2)
    assert wards.crs.to_epsg() == 4326
    assert comparison_geometry(wards)["type"] == "MultiPolygon"
    with pytest.raises(ScientificValidationError, match="Expected 3 wards"):
        validate_boundaries(path, "ward", 3)
    path.write_text(json.dumps({"type": "FeatureCollection", "features": [first, first]}))
    with pytest.raises(ScientificValidationError, match="unique"):
        validate_boundaries(path, "ward", 2)
    first["geometry"] = {"type": "Point", "coordinates": [77.5, 12.9]}
    path.write_text(json.dumps({"type": "FeatureCollection", "features": [first, second]}))
    with pytest.raises(ScientificValidationError, match="valid polygons"):
        validate_boundaries(path, "ward", 2)


def test_csv_schema_mapping_and_byte_identical_provenance(tmp_path: Path) -> None:
    source = tmp_path / "synthetic.csv"
    source.write_bytes(b"period,one,three\r\n2021,100.0,94.9719\r\n")
    rows = validate_csv(
        source,
        "annual_coverage",
        {
            "year": "period",
            "coverage_ge_1_pct": "one",
            "coverage_ge_3_pct": "three",
        },
    )
    assert str(rows[0]["coverage_ge_3_pct"]) == "94.9719"
    copy = tmp_path / "copy.csv"
    record = preserve_csv(source, copy, "annual_coverage")
    assert copy.read_bytes() == source.read_bytes()
    assert record.sha256 == hashlib.sha256(source.read_bytes()).hexdigest()
    with pytest.raises(ScientificValidationError, match="headers"):
        validate_csv(source, "annual_coverage")


def test_invalid_csv_and_cross_checks(tmp_path: Path) -> None:
    path = tmp_path / "cloud.csv"
    path.write_text("scene_id,acquired_date,cloud_cover_pct\nx,2021-04-03,105\n")
    with pytest.raises(ScientificValidationError, match="line 2"):
        validate_csv(path, "scene_cloud")
    path.write_text("scene_id,acquired_date,cloud_cover_pct\nx,2021-04-03,30\n")
    clouds = validate_csv(path, "scene_cloud")
    warnings = cross_checks(
        {
            "scene_cloud": clouds,
            "annual_coverage": [],
            "scene_local": [],
            "threshold_summary": [{"cloud_lt_pct": 30, "scene_count": 1}],
        }
    )
    assert len(warnings) == 2
    assert warnings[0].startswith("Scene cloud count below 30%")


def test_mock_ward_catalog_and_download(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import io

    from geoheat.acquisition import boundaries

    package = {
        "name": boundaries.PACKAGE,
        "resources": [{"id": "synthetic-resource", "url": "https://example.org/wards.geojson"}],
    }

    def fake_open(url: str) -> io.BytesIO:
        if "package_show" in url:
            return io.BytesIO(json.dumps({"success": True, "result": package}).encode())
        assert url == "https://example.org/wards.geojson"
        return io.BytesIO(b"fixture bytes")

    monkeypatch.setattr(boundaries, "_open", fake_open)
    metadata = boundaries.catalog_metadata()
    output = tmp_path / "fixture.geojson"
    assert boundaries.download_resource(metadata, "synthetic-resource", output).endswith(".geojson")
    assert output.read_bytes() == b"fixture bytes"
    with pytest.raises(ScientificValidationError, match="unique resource ID"):
        boundaries.download_resource(metadata, "unknown", output)
