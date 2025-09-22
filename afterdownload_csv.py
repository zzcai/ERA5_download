#!/usr/bin/env python3
import sys
import glob
from pathlib import Path
from typing import Dict, List

import xarray as xr
import pandas as pd

# --- Configuration ---
GLOB_PATTERN = "extracted_nc/**/*.nc"     # adjust if needed
OUTPUT_CSV = "era5_single_pixel_timeseries.csv"
ENGINE_ORDER = ("netcdf4", "h5netcdf")    # try these in order

# For dropping constant coord columns if they leak into the DataFrame
LAT_NAMES = ("latitude", "lat", "y")
LON_NAMES = ("longitude", "lon", "x")

# Map raw ERA5 variable names to clearer, unit-annotated column names
RENAME_CANONICAL = {
    "t2m": "t2m_K",
    "2m_temperature": "t2m_K",
    "tp": "tp_m",
    "total_precipitation": "tp_m",
}

TIME_NAME_CANDIDATES = ("time", "valid_time", "date", "day", "days")

def open_nc(path: str) -> xr.Dataset:
    last_err = None
    for eng in ENGINE_ORDER:
        try:
            return xr.open_dataset(path, engine=eng, decode_times=True)
        except Exception as e:
            last_err = e
    raise RuntimeError(f"Could not open {path!r} with any engine {ENGINE_ORDER}: {last_err}")

def normalize_ds(ds: xr.Dataset) -> xr.Dataset:
    # If ERA5 added expver with multiple entries, select one (prefer 1)
    if "expver" in ds.dims and ds.sizes["expver"] > 1:
        vals = ds["expver"].values.tolist()
        sel = 1 if 1 in vals else vals[0]
        ds = ds.sel(expver=sel).drop_vars("expver")
    # Remove singleton dims (lat/lon/etc.)
    return ds.squeeze(drop=True)

def pick_data_var(ds: xr.Dataset) -> str:
    # Prefer a variable that varies over some dimension (usually time-like)
    candidates = list(ds.data_vars)
    if not candidates:
        raise ValueError("No data variables found.")
    # If multiple, prefer known names
    for p in ("2m_temperature", "t2m", "total_precipitation", "tp"):
        if p in candidates:
            return p
    return candidates[0]

def detect_time_dim(ds: xr.Dataset, var: str) -> str:
    """Find the time-like dimension for the selected variable."""
    da = ds[var]
    dims = list(da.dims)

    # 1) obvious names
    for cand in TIME_NAME_CANDIDATES:
        if cand in dims:
            return cand

    # 2) look for a coord with datetime dtype or CF 'since' units
    for d in dims:
        if d in ds.coords:
            c = ds.coords[d]
            if pd.api.types.is_datetime64_any_dtype(c.dtype):
                return d
            units = c.attrs.get("units", "")
            if isinstance(units, str) and " since " in units:
                return d

    # 3) heuristic: choose the only non-spatial, non-trivial (>1) dim
    non_time = set(LAT_NAMES + LON_NAMES + ("expver",))
    long_dims = [d for d in dims if ds.sizes.get(d, 0) > 1 and d not in non_time]
    if len(long_dims) == 1:
        return long_dims[0]

    # 4) last resort: first dim with length > 1
    for d in dims:
        if ds.sizes.get(d, 0) > 1:
            return d

    raise ValueError(f"Could not identify a time-like dimension for variable '{var}'. Dims: {dims}")

def df_from_file(path: str) -> pd.DataFrame:
    with open_nc(path) as ds:
        ds = normalize_ds(ds)
        var = pick_data_var(ds)

        tdim = detect_time_dim(ds, var)
        # standardize the name to 'time'
        if tdim != "time":
            ds = ds.rename({tdim: "time"})

        # Build DataFrame with one column (the variable), indexed by 'time'
        df = ds[[var]].to_dataframe().reset_index()

        # Drop constant coord columns like lat/lon if present
        for name in list(df.columns):
            if name in LAT_NAMES + LON_NAMES and df[name].nunique(dropna=False) <= 1:
                df = df.drop(columns=[name])

        if "time" not in df.columns:
            raise ValueError(f"'time' column missing after standardization for {path}")

        df["time"] = pd.to_datetime(df["time"])

        # Rename variable to canonical column name
        out_col = RENAME_CANONICAL.get(var, var)
        if out_col != var:
            df = df.rename(columns={var: out_col})

        return df[["time", out_col]]

def main():
    files = sorted(glob.glob(GLOB_PATTERN, recursive=True))
    if not files:
        print(f"No files matched pattern: {GLOB_PATTERN}", file=sys.stderr)
        sys.exit(1)

    # Load all files into per-variable frames
    per_var: Dict[str, List[pd.DataFrame]] = {}
    skipped: List[tuple] = []

    for f in files:
        try:
            df = df_from_file(f)
            var_col = [c for c in df.columns if c != "time"][0]
            per_var.setdefault(var_col, []).append(df)
        except Exception as e:
            skipped.append((f, str(e)))

    # Concatenate per variable along rows, sort & drop duplicate timestamps
    series_frames: List[pd.DataFrame] = []
    for var_col, frames in per_var.items():
        merged = pd.concat(frames, ignore_index=True)
        merged = merged.sort_values("time")
        merged = merged.drop_duplicates(subset=["time"], keep="last")
        series_frames.append(merged)

    if not series_frames:
        print("No data could be assembled from the input files.", file=sys.stderr)
        if skipped:
            print("Skipped files:")
            for f, msg in skipped:
                print(f" - {f}: {msg}")
        sys.exit(2)

    # Outer-join variables on 'time'
    from functools import reduce
    df_all = reduce(lambda l, r: pd.merge(l, r, on="time", how="outer"), series_frames)
    df_all = df_all.sort_values("time").reset_index(drop=True)

    Path(OUTPUT_CSV).write_text(df_all.to_csv(index=False))
    print(f"Wrote {OUTPUT_CSV} with {len(df_all):,} rows and columns: {list(df_all.columns)}")

    if skipped:
        print("Some files were skipped:")
        for f, msg in skipped:
            print(f" - {f}: {msg}")

if __name__ == "__main__":
    main()
