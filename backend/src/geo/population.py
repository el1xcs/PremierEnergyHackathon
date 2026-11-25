"""WorldPop-calibrated population overlay and Voronoi substation catchment zones."""

from __future__ import annotations

import functools
import math
from pathlib import Path
from typing import Any, Sequence

import numpy as np
from scipy.spatial import Voronoi
from shapely.geometry import Point, Polygon, mapping

from src.grid.moldova_network import BUS_SPECS, BusSpec

# Simplified national boundary of the Republic of Moldova (lon, lat),
# tracing the Prut (west), northern Briceni-Naslavcea arc, and Dniester/Left Bank (east).
MOLDOVA_BORDER_COORDS: tuple[tuple[float, float], ...] = (
    (26.62, 48.26),  # Criva / Lipcani NW
    (26.95, 48.42),  # Briceni N
    (27.58, 48.49),  # Naslavcea (northernmost)
    (28.05, 48.35),  # Otaci
    (28.32, 48.16),  # Soroca
    (28.88, 48.02),  # Camenca
    (29.18, 47.82),  # Ribnita N
    (29.32, 47.55),  # Dubasari N
    (29.55, 47.20),  # Grigoriopol
    (29.92, 46.92),  # Tiraspol E
    (30.12, 46.62),  # Cuciurgan / Dnestrovsc
    (30.16, 46.42),  # Palanca (easternmost)
    (29.72, 46.46),  # Stefan Voda S
    (29.35, 46.42),  # Causeni S
    (28.98, 46.30),  # Basarabeasca
    (28.85, 46.12),  # Ceadir-Lunga E
    (28.76, 45.85),  # Taraclia S
    (28.56, 45.64),  # Vulcanesti S
    (28.22, 45.47),  # Giurgiulesti (southernmost)
    (28.12, 45.75),  # Cahul S (Prut)
    (28.14, 46.10),  # Cantemir
    (28.16, 46.48),  # Leova
    (28.04, 46.82),  # Hincesti W / Albița
    (27.76, 47.21),  # Ungheni (Prut)
    (27.55, 47.52),  # Falesti / Sculeni
    (27.20, 47.86),  # Costesti-Stanca
    (26.90, 48.05),  # Edinet W / Prut
    (26.62, 48.26),  # Close loop
)


def _moldova_border_polygon() -> Polygon:
    poly = Polygon(MOLDOVA_BORDER_COORDS)
    return poly if poly.is_valid else poly.buffer(0)


def _approx_area_km2(geom: Any, ref_lat: float) -> float:
    """Approximate polygon area in km^2 using local equirectangular scaling."""
    km_per_deg_lat = 111.32
    km_per_deg_lon = 111.32 * math.cos(math.radians(ref_lat))
    return round(float(geom.area) * km_per_deg_lat * km_per_deg_lon, 1)


def _md_load_buses() -> list[BusSpec]:
    return [spec for spec in BUS_SPECS if spec.country == "MD" and spec.load_weight > 0.0]


def load_worldpop_raster_overrides(tif_path: str | Path) -> dict[str, int]:
    """Aggregate population per Voronoi zone from a WorldPop Moldova GeoTIFF if present.

    Falls back to calibrated ``BUS_SPECS`` population estimates if ``tif_path``
    does not exist or ``rasterio`` is not installed.
    """
    path = Path(tif_path)
    default_map = {spec.bus_id: int(spec.population_est) for spec in _md_load_buses()}
    if not path.exists():
        return default_map

    try:
        import rasterio
        from rasterio.mask import mask
    except ImportError:
        return default_map

    zones = _build_clipped_voronoi_zones()
    overrides: dict[str, int] = {}
    with rasterio.open(path) as src:
        nodata = src.nodata
        for zone in zones:
            out_img, _ = mask(src, [zone["geometry"]], crop=True)
            arr = out_img[0]
            if nodata is not None:
                valid = arr[(arr != nodata) & (arr > 0)]
            else:
                valid = arr[arr > 0]
            overrides[zone["bus_id"]] = int(round(float(valid.sum()))) if valid.size else zone["population"]
    return overrides


@functools.lru_cache(maxsize=1)
def _build_clipped_voronoi_zones() -> list[dict[str, Any]]:
    """Build and cache Voronoi catchment polygons clipped to Moldova's border."""
    border = _moldova_border_polygon()
    load_buses = _md_load_buses()

    points = np.array([(spec.lon, spec.lat) for spec in load_buses], dtype=float)
    # Four distant mirror points guarantee bounded Voronoi regions for all real buses
    anchors = np.array(
        [
            [20.0, 40.0],
            [38.0, 40.0],
            [38.0, 55.0],
            [20.0, 55.0],
        ],
        dtype=float,
    )
    vor = Voronoi(np.vstack([points, anchors]))

    zones: list[dict[str, Any]] = []
    for i, spec in enumerate(load_buses):
        region_idx = vor.point_region[i]
        vert_indices = vor.regions[region_idx]
        if not vert_indices or -1 in vert_indices:
            # Defensive fallback: small circle buffered around substation
            cell = Point(spec.lon, spec.lat).buffer(0.25)
        else:
            cell = Polygon([vor.vertices[v] for v in vert_indices])
            if not cell.is_valid:
                cell = cell.buffer(0)

        clipped = cell.intersection(border)
        if not clipped.is_valid:
            clipped = clipped.buffer(0)
        if clipped.is_empty:
            clipped = Point(spec.lon, spec.lat).buffer(0.05).intersection(border)

        area_km2 = max(_approx_area_km2(clipped, spec.lat), 1.0)
        pop = int(spec.population_est)
        density = round(pop / area_km2, 1)

        zones.append(
            {
                "bus_id": spec.bus_id,
                "label": spec.name,
                "region": spec.region,
                "lat": spec.lat,
                "lon": spec.lon,
                "population": pop,
                "area_km2": area_km2,
                "pop_density_per_km2": density,
                "geometry": mapping(clipped),
            }
        )

    return zones


def build_catchment_geojson(
    bus_shed_fraction: dict[str, float] | None = None,
    islanded_buses: Sequence[str] | None = None,
    blacked_out_buses: Sequence[str] | None = None,
    population_overrides: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Return a GeoJSON FeatureCollection of Moldova substation catchment zones."""
    shed_map = bus_shed_fraction or {}
    island_set = set(islanded_buses or ())
    blackout_set = set(blacked_out_buses or ())

    features: list[dict[str, Any]] = []
    total_pop = 0
    total_affected = 0

    for zone in _build_clipped_voronoi_zones():
        bus_id = zone["bus_id"]
        pop = int(population_overrides[bus_id]) if population_overrides and bus_id in population_overrides else zone["population"]
        shed_frac = min(1.0, max(0.0, float(shed_map.get(bus_id, 0.0))))
        affected = int(round(pop * shed_frac))
        is_islanded = bus_id in island_set
        is_blacked_out = bus_id in blackout_set or shed_frac >= 0.99

        if is_blacked_out:
            status = "blackout"
        elif is_islanded and shed_frac > 0.0:
            status = "islanded"
        elif shed_frac > 0.0:
            status = "stressed"
        elif is_islanded:
            status = "islanded_served"
        else:
            status = "normal"

        total_pop += pop
        total_affected += affected

        features.append(
            {
                "type": "Feature",
                "properties": {
                    "bus_id": bus_id,
                    "label": zone["label"],
                    "region": zone["region"],
                    "lat": zone["lat"],
                    "lon": zone["lon"],
                    "population": pop,
                    "area_km2": zone["area_km2"],
                    "pop_density_per_km2": zone["pop_density_per_km2"],
                    "shed_fraction": round(shed_frac, 4),
                    "people_affected": affected,
                    "is_islanded": is_islanded,
                    "is_blacked_out": is_blacked_out,
                    "status": status,
                },
                "geometry": zone["geometry"],
            }
        )

    return {
        "type": "FeatureCollection",
        "metadata": {
            "source": "WorldPop / NBS calibrated substation Voronoi catchments",
            "zone_count": len(features),
            "total_population": total_pop,
            "total_people_affected": total_affected,
        },
        "features": features,
    }
