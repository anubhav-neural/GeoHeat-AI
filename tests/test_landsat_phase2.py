from datetime import date
from pathlib import Path

import numpy as np
import pytest

from geoheat.acquisition.landsat import (
    Grid,
    common_valid,
    load_options,
    local_composite,
    qa_clear,
    scale_band,
    season_window,
)
from geoheat.acquisition.pipeline import summarize_audit
from geoheat.config import Settings
from geoheat.errors import ScientificValidationError


def test_qa_pixel_bits_and_radiometric_saturation() -> None:
    qa = np.array([0, *[1 << i for i in range(6)], 1 << 6, 1 << 7, 0])
    saturation = np.array([0] * 9 + [512])
    assert qa_clear(qa, saturation).tolist() == [True, *[False] * 6, True, True, False]


def test_official_scaling() -> None:
    digital_numbers = np.array([10_000])
    assert scale_band("ST_B10", digital_numbers).item() == pytest.approx(183.1802)
    assert scale_band("ST_QA", np.array([123])).item() == pytest.approx(1.23)
    for band in ("SR_B4", "SR_B5", "SR_B6"):
        assert scale_band(band, digital_numbers).item() == pytest.approx(0.075)


def test_composite_and_common_mask() -> None:
    stack = np.array([[280.0, 305.0, np.nan], [300.0, 295.0, np.nan], [290.0, np.nan, np.inf]])
    primary, counts = local_composite(stack, 3)
    sensitivity, _ = local_composite(stack, 2)
    assert counts.tolist() == [3, 2, 0]
    np.testing.assert_equal(primary, [290, np.nan, np.nan])
    np.testing.assert_equal(sensitivity, [290, 300, np.nan])
    assert common_valid([counts, np.array([2, 3, 0])], 3).tolist() == [False, False, False]
    assert common_valid([counts, np.array([2, 3, 0])], 2).tolist() == [True, True, False]
    missing, zero = local_composite(np.zeros((0, 3)), 3)
    np.testing.assert_equal(missing, [np.nan] * 3)
    np.testing.assert_equal(zero, [0] * 3)


def test_grid_and_season(settings: Settings, config_dir: Path) -> None:
    grid = Grid.from_settings(settings, load_options(config_dir / "landsat_pipeline.yaml"))
    assert grid.crs == "EPSG:32643"
    assert grid.transform == [100, 0, 0, 0, -100, 0]
    assert season_window(settings, 2020) == (date(2020, 3, 1), date(2020, 6, 1))


def test_derived_timing_and_coverage() -> None:
    report = summarize_audit(
        {
            "coverage_counts": {
                "pixels_total": 40,
                "pixels_at_least_one": 33,
                "pixels_at_primary": 12,
            },
            "selected_scene_count": 2,
            "scenes": [
                {"valid_pixels": 20, "season_day": 2},
                {"valid_pixels": 30, "season_day": 7},
            ],
        }
    )
    assert report["acquisition_timing"]["median_season_day"] == 4.5
    assert report["scenes"][0]["local_valid_pct"] == 50
    assert report["coverage_pct"] == {"at_least_one": 82.5, "at_primary": 30}
    with pytest.raises(ScientificValidationError, match="no valid analysis"):
        summarize_audit({"coverage_counts": {"pixels_total": 0}})
