import os
from concurrent.futures import ThreadPoolExecutor, as_completed
import cdsapi

client = cdsapi.Client()  # respects ~/.cdsapirc for URL/key

dataset = "derived-era5-single-levels-daily-statistics"

months_half1 = ["01", "02", "03", "04", "05", "06"]
months_half2 = ["07", "08", "09", "10", "11", "12"]
days = [f"{d:02d}" for d in range(1, 32)]  # CDS ignores invalid days

# Build all half-year jobs first
jobs = []
for year in range(2018, 2025):  # inclusive of 2024
    for half, months in enumerate([months_half1, months_half2], start=1):
        target = f"era5_{year}_H{half}.nc"
        request = {
            "product_type": "reanalysis",
            "variable": [
                "2m_temperature",
                "total_precipitation",
            ],
            "year": str(year),
            "month": months,
            "day": days,
            "daily_statistic": "daily_mean",
            "time_zone": "utc+01:00",
            "frequency": "1_hourly",
            "area": [55.69, 13.57, 55.67, 13.6],
            "format": "netcdf",  # be explicit
        }
        jobs.append((request, target))

def already_downloaded(path: str) -> bool:
    return os.path.exists(path) and os.path.getsize(path) > 0

def run_job(req_target):
    req, target = req_target
    if already_downloaded(target):
        return f"Skip (exists): {target}"
    # cdsapi has built-in polling/retry; this call blocks until completion
    client.retrieve(dataset, req).download(target)
    return f"Done: {target}"

# Adjust max_workers based on your network and CDS politeness (2–4 recommended)
MAX_WORKERS = 14

print(f"Submitting {len(jobs)} jobs with up to {MAX_WORKERS} concurrent workers...")
results = []
with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
    futures = {ex.submit(run_job, jt): jt[1] for jt in jobs}
    for fut in as_completed(futures):
        target = futures[fut]
        try:
            msg = fut.result()
        except Exception as e:
            msg = f"Failed: {target} -> {e}"
        print(msg)
        results.append(msg)

print("All tasks finished.")
