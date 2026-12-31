#!/bin/sh
# Write docs/viewer/data/viewer-data.json from the bus fixture, the way
# .gitea/workflows/pages.yml does, so `zensical serve` finds the viewer data.
# The directory is gitignored.
set -e
cd "$(dirname "$0")/.."
D=tests/fixtures/bus
OUT=docs/viewer/data
mkdir -p $OUT
uv run sas-parse --code-dir $D/jobs --log-dir $D/logs \
  --estate bus --output $OUT/provenance.json \
  --metadata-run $D/metadata_run/01940b2e-3c5d-7a1f-8e62-4b7c9d0a2e15 \
  --columns $D/bus_columns_export.csv \
  --report $OUT/parse_report.json
uv run sas-openlineage --input $OUT/provenance.json \
  --output $OUT/openlineage.json
uv run sas-viewer-data --input $OUT/openlineage.json \
  --output $OUT/viewer-data.json
rm $OUT/provenance.json $OUT/parse_report.json
