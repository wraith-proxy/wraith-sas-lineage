#!/bin/sh
# Build docs/viewer-local/ from your own jobs in inputs/: the same viewer page
# as docs/viewer/ with your data, served at /viewer-local/ beside the bus one.
# Both inputs/ and docs/viewer-local/ are gitignored, so CI never publishes it.
set -e
cd "$(dirname "$0")/.."
OUT=.local/out
PAGE=docs/viewer-local
mkdir -p $OUT $PAGE/data
set --
if [ -f inputs/metadata/columns.csv ]; then
  set -- --columns inputs/metadata/columns.csv
fi
uv run sas-parse --code-dir inputs/code --log-dir inputs/logs \
  --flow-inventory inputs/flow.xlsx \
  --output $OUT/provenance.json --report $OUT/parse_report.json "$@"
uv run sas-openlineage --input $OUT/provenance.json \
  --output $OUT/openlineage.json
uv run sas-viewer-data --input $OUT/openlineage.json \
  --output $PAGE/data/viewer-data.json
cp docs/viewer/*.js $PAGE/
sed 's/Lineage viewer</Lineage viewer (local)</' docs/viewer/index.html \
  > $PAGE/index.html
echo "Now: uv run zensical serve, then http://localhost:8000/viewer-local/"
