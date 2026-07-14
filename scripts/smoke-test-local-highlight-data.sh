#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
data_dir="${PRISM_TESTDATA_DIR:-${1:-$HOME/langlive-hackathon-data}}"
output_dir="${PRISM_SMOKE_OUTPUT_DIR:-$(mktemp -d "${TMPDIR:-/tmp}/prism-highlight-smoke.XXXXXX")}"

if [[ ! -d "$data_dir" ]]; then
  echo "test data directory does not exist: $data_dir" >&2
  exit 2
fi

mkdir -p "$output_dir"
shopt -s nullglob
videos=("$data_dir"/*_video.mp4)
if [[ ${#videos[@]} -eq 0 ]]; then
  echo "no *_video.mp4 files found in: $data_dir" >&2
  exit 2
fi

cd "$repo_root"
tested=0
for video in "${videos[@]}"; do
  dataset="$(basename "$video" _video.mp4)"
  log="$data_dir/${dataset}_log.csv"
  project="$output_dir/${dataset}_project.json"
  if [[ ! -f "$log" ]]; then
    echo "missing matching log for $video: $log" >&2
    exit 2
  fi

  echo "generating dataset $dataset"
  python3 -m backend generate \
    --video "$video" \
    --chat-log "$log" \
    --output "$project" \
    --title "$dataset"
  python3 -m backend validate "$project"
  tested=$((tested + 1))
done

echo "validated $tested dataset(s); artifacts: $output_dir"
