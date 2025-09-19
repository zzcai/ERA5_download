import cdsapi, os
from pathlib import Path

c = cdsapi.Client()
dataset = "reanalysis-era5-single-levels"  # hourly fields
area = [55.7, 13.5, 55.6, 13.6]

months = [f"{m:02d}" for m in range(1, 10)]
days = [f"{d:02d}" for d in range(1, 32)]
times = [f"{h:02d}:00" for h in range(24)]

variables = [
    "10m_u_component_of_wind",
    "10m_v_component_of_wind",
    "2m_temperature",
    "total_precipitation",
    "lake_bottom_temperature",
    "lake_cover",
    "lake_depth",
    "lake_ice_depth",
    "lake_ice_temperature",
    "lake_mix_layer_depth",
    "lake_mix_layer_temperature",
    "lake_shape_factor",
    "lake_total_layer_temperature",
]

Path("hourly").mkdir(exist_ok=True)

for m in months:
    req = {
        "product_type": "reanalysis",
        "variable": variables,
        "year": "2025",
        "month": [m],
        "day": days,
        "time": times,
        "area": area,
        "format": "netcdf",
    }
    c.retrieve(dataset, req).download(f"hourly/era5_hourly_2025-{m}.nc")
