"""Publication maps using only local raster data and a noninteractive renderer."""

from pathlib import Path
from typing import Any

import numpy as np
import rasterio


def save_maps(run: dict[str, Any], rasters: Path, output: Path, *, dpi: int = 300) -> list[Path]:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.colors import BoundaryNorm, ListedColormap
    from matplotlib.figure import Figure
    from matplotlib.ticker import MaxNLocator, ScalarFormatter

    output.mkdir(parents=True, exist_ok=True)
    products = {
        "lst": ("lst_c", "Land surface temperature", "Temperature (°C)", "inferno"),
        "count": (
            "valid_observation_count",
            "Valid observations",
            "Observations per pixel",
            "cividis",
        ),
        "uncertainty": (
            "st_qa_k",
            "Thermal retrieval uncertainty",
            "Median scene ST_QA (K)",
            "viridis",
        ),
        "quality": ("valid_primary", "Primary quality mask", "Primary eligibility", "binary"),
    }
    paths = []
    for item in run["exports"]:
        if item["layer"] not in products:
            continue
        band, title, units, palette = products[item["layer"]]
        with rasterio.open(rasters / item["filename"]) as source:
            data = source.read(item["bands"].index(band) + 1, masked=True)
            west, south, east, north = source.bounds
            crs = source.crs.to_string()
        figure = Figure(figsize=(8.5, 6.5), layout="constrained")
        FigureCanvasAgg(figure)
        ax = figure.subplots()
        from matplotlib import colormaps

        cmap = colormaps[palette].copy()
        norm = None
        if item["layer"] == "quality":
            cmap = ListedColormap(["#cbd5e1", "#126457"])
            norm = BoundaryNorm([-0.5, 0.5, 1.5], cmap.N)
        cmap = cmap.with_extremes(bad="#f6f3ef")
        raster = ax.imshow(
            np.ma.masked_invalid(data),
            extent=(west, east, south, north),
            origin="upper",
            interpolation="nearest",
            cmap=cmap,
            norm=norm,
        )
        bar = figure.colorbar(raster, ax=ax, shrink=0.81, pad=0.03, label=units)
        if item["layer"] == "quality":
            bar.set_ticks([0, 1], labels=["Below threshold", "Valid"])
        if item["layer"] == "count":
            bar.locator = MaxNLocator(integer=True)
            bar.update_ticks()
        for axis in (ax.xaxis, ax.yaxis):
            axis.set_major_locator(MaxNLocator(5))
            axis.set_major_formatter(ScalarFormatter(useOffset=False))
        ax.set(xlabel="Easting (m)", ylabel="Northing (m)", aspect="equal")
        ax.set_title(f"{title} · {item['year']}", loc="left", fontweight="bold")
        study = run.get("study", {})
        place = study.get("city", "Bengaluru")
        first = study.get("season_start", "03-01")
        last = study.get("season_end", "05-31")
        figure.suptitle(
            f"{place} | {first} to {last} | {crs} | NoData shown in pale gray", fontsize=10
        )
        path = output / f"{item['year']}_{item['layer']}.png"
        figure.savefig(path, dpi=dpi, facecolor="white")
        paths.append(path)
    return paths
