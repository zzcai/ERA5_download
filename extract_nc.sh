mkdir -p extracted_nc
for f in era5_*_H*.nc; do
  if file "$f" | grep -q 'Zip archive data'; then
    b="$(basename "$f" .nc)"
    unzip -o "$f" -d "extracted_nc/$b"
  else
    # it's already a true NetCDF; keep it with the others
    cp "$f" extracted_nc/
  fi
done
