#!/usr/bin/env bash
set -euo pipefail

DEST="${XDG_DATA_HOME:-$HOME/.local/share}/nautilus-python/extensions"
FILES=(
  ffmpeg_tools.py
  ffmpeg_batch.py
  file_tools.py
  file_batch.py
  qemu_convert.py
)

for file in "${FILES[@]}"; do
  rm -f "$DEST/$file"
done

if command -v nautilus >/dev/null 2>&1; then
  nautilus -q 2>/dev/null || true
  echo "Nautilus reloaded (it restarts on next launch)."
fi

echo "Removed Nautilus extensions from $DEST"
