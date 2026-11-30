"""Synthetic raster, vector and regression checks without network or satellite data."""

from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.transform import from_origin
from sklearn.linear_model import LinearRegression

from geoheat.config import Settings
from geoheat.errors import ScientificValidationError
from geoheat.experiments import record_run
from geoheat.provenance import DatasetProvenance


def run_smoke(settings: Settings, runs: Path, *, code_revision: str | None = None) -> Path:
    study = settings.study_area
    points = gpd.GeoSeries.from_xy([77.59, 77.60], [12.97, 12.98], crs=4326)
    projected = points.to_crs(study.crs)
    round_trip = projected.to_crs(4326)
    vector_ok = points.geom_equals_exact(round_trip, tolerance=1e-7).all()

    pixels = np.array([[28, 30], [32, 34]], dtype="float32")
    resolution = study.analytical_resolution_m
    with TemporaryDirectory(prefix="geoheat-synthetic-") as temporary:
        raster = Path(temporary) / "synthetic.tif"
        with rasterio.open(
            raster,
            "w",
            driver="GTiff",
            width=2,
            height=2,
            count=1,
            dtype="float32",
            crs=study.crs,
            transform=from_origin(projected.iloc[0].x, projected.iloc[0].y, resolution, resolution),
        ) as dataset:
            dataset.write(pixels, 1)
        with rasterio.open(raster) as dataset:
            raster_ok = (
                dataset.res == (resolution, resolution)
                and dataset.crs == rasterio.crs.CRS.from_string(study.crs)
                and np.array_equal(dataset.read(1), pixels)
            )
        provenance = DatasetProvenance.from_file(
            raster,
            dataset_id="synthetic_smoke_grid",
            dataset_version="1",
            data_kind="synthetic",
            source="geoheat.smoke",
            recorded_at=datetime.now(UTC),
        )

    model = LinearRegression().fit([[0], [1], [2]], [28, 30, 32])
    checks = {
        "vector_reprojection": bool(vector_ok),
        "raster_round_trip": bool(raster_ok),
        "synthetic_regression": bool(np.allclose(model.predict([[3]]), [34])),
    }
    destination = record_run(
        runs,
        name="synthetic_smoke",
        seed=settings.experiments.seeds[0],
        settings=settings,
        inputs=[provenance],
        checks=checks,
        code_revision=code_revision,
    )
    if not all(checks.values()):
        raise ScientificValidationError(f"Synthetic smoke check failed. Run record: {destination}")
    return destination
