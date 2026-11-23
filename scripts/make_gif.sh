#!/usr/bin/env bash
# Build the README demo GIF from a Playwright video (D32).
#
# Usage: scripts/make_gif.sh [input.webm] [output.gif]
# The output is trimmed to 30 s and retried at lower fps/scale until it is
# below the 6 MB budget.
set -euo pipefail

input="${1:-ui/test-results/demo-raw.webm}"
output="${2:-docs/assets/demo.gif}"
max_bytes=6291456

if [[ ! -f "$input" ]]; then
  echo "make_gif: input video not found: $input" >&2
  exit 2
fi

mkdir -p "$(dirname "$output")"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

for fps in 10 8 6 5; do
  for width in 960 760 560; do
    candidate="$work/demo-${fps}-${width}.gif"
    # `-t 30` keeps the GIF inside the duration budget; the palette filter is
    # the one documented in D32.
    ffmpeg -hide_banner -loglevel error -y -t 30 -i "$input" \
      -vf "fps=${fps},scale=${width}:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse" \
      -loop 0 "$candidate"
    size=$(stat -c %s "$candidate")
    if (( size <= max_bytes )); then
      cp "$candidate" "$output"
      duration=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$output")
      echo "make_gif: wrote $output (${size} bytes, ${duration}s, fps=${fps}, width=${width})"
      exit 0
    fi
  done
done

echo "make_gif: could not produce a GIF below ${max_bytes} bytes" >&2
exit 1
