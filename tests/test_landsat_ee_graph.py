"""Mocked Earth Engine SDK serialization. These tests never contact Google."""

from pathlib import Path

import pytest

from geoheat.acquisition.landsat import Grid, load_options
from geoheat.acquisition.landsat_ee import (
    annual_product,
    common_valid_image,
    export_image,
    split_exports,
    start_drive_export,
)
from geoheat.acquisition.recovery import plan_export
from geoheat.acquisition.supporting import availability
from geoheat.config import Settings


def test_earth_engine_graph_and_export(
    config_dir: Path, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    ee = pytest.importorskip("ee")
    api = pytest.importorskip("ee.apitestcase")
    ee.Reset()
    monkeypatch.setattr(ee.data, "_install_cloud_api_resource", lambda: None)
    monkeypatch.setattr(ee.data, "getAlgorithms", api.GetAlgorithms)
    ee.Initialize(None, "", project="offline-graph-test")
    try:
        options = load_options(config_dir / "landsat_pipeline.yaml")
        grid = Grid.from_settings(settings, options)
        region = ee.Geometry.Point([77.5946, 12.9716]).buffer(20_000, 1)
        products = [annual_product(settings, options, region, grid, year) for year in (2020, 2021)]
        common = common_valid_image(products, 3, region)
        audit = products[0].audit.serialize()
        assert all(name in audit for name in ("QA_RADSAT", "L2SP", "ST_QA", "EPSG:32643"))
        assert "GOOGLE/DYNAMICWORLD/V1" in availability(settings, region, 2020).serialize()
        export = export_image(products[0], options, common, region)
        assert "lst_k_common" in export.serialize()
        assert set(split_exports(export)) == {"lst", "count", "uncertainty", "quality"}
        image, bands = split_exports(export)["lst"]
        entry = plan_export(image, "test-run", 2020, "lst", bands)
        restored = ee.Image(ee.deserializer.decode(entry["recipe"]))
        assert "lst_c" in restored.serialize()
        assert "lst_k_common" in restored.serialize()
        assert (
            "MODIS/061/MOD11A2"
            in availability(settings, region, 2020, include_modis=True).serialize()
        )
        seen = {}

        class Task:
            def start(self) -> None:
                seen["started"] = True

        def to_drive(**kwargs: object) -> Task:
            seen.update(kwargs)
            return Task()

        monkeypatch.setattr(ee.batch.Export.image, "toDrive", to_drive)
        start_drive_export(export, 2020, region, grid, "some-folder")
        assert seen["started"] is True
        assert seen["crsTransform"] == [100, 0, 0, 0, -100, 0]
        assert seen["formatOptions"] == {"cloudOptimized": True, "noData": -9999}
    finally:
        ee.Reset()
