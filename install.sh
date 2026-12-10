#!/usr/bin/env bash
set -euo pipefail

MODE="install"
LINK=0

usage() {
  cat <<'EOF'
Usage: ./install.sh [--link] [--check]

Installs the Nautilus extensions into:
  ${XDG_DATA_HOME:-$HOME/.local/share}/nautilus-python/extensions

Options:
  --link      Symlink the files instead of copying (for development).
  --check     Only check dependencies; do not install anything.
  -h, --help  Show this help.
EOF
}

for arg in "$@"; do
  case "$arg" in
    --link) LINK=1 ;;
    --check) MODE="check" ;;
    -h|--help) usage; exit 0 ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$SCRIPT_DIR/extensions"
DEST="${XDG_DATA_HOME:-$HOME/.local/share}/nautilus-python/extensions"
FILES=(
  ffmpeg_tools.py
  ffmpeg_batch.py
  file_tools.py
  file_batch.py
  qemu_convert.py
)

detect_family() {
  local id=""
  if [ -r /etc/os-release ]; then
    # shellcheck disable=SC1091
    . /etc/os-release
    id="${ID:-} ${ID_LIKE:-}"
  fi
  case "$id" in
    *arch*) echo "arch" ;;
    *debian*|*ubuntu*) echo "debian" ;;
    *fedora*|*rhel*) echo "fedora" ;;
    *) echo "unknown" ;;
  esac
}

_glob_exists() { compgen -G "$1" >/dev/null 2>&1; }

has_nautilus_python() {
  _glob_exists '/usr/lib/nautilus/extensions-*/libnautilus-python.so' && return 0
  _glob_exists '/usr/lib64/nautilus/extensions-*/libnautilus-python.so' && return 0
  _glob_exists '/usr/lib/*-linux-gnu/nautilus/extensions-*/libnautilus-python.so' && return 0
  _glob_exists '/usr/lib*/nautilus/extensions-*/libnautilus-python.so' && return 0
  return 1
}

print_install_hint() {
  local family="$1"
  echo "Install the missing dependencies with:"
  case "$family" in
    arch)
      echo "  sudo pacman -S --needed nautilus-python ffmpeg zenity qemu-img \\"
      echo "    imagemagick poppler ghostscript p7zip zip unzip libarchive unrar zstd xz bzip2"
      ;;
    debian)
      echo "  sudo apt install python3-nautilus ffmpeg zenity qemu-utils \\"
      echo "    imagemagick poppler-utils ghostscript p7zip-full zip unzip libarchive-tools unrar zstd xz-utils bzip2"
      ;;
    fedora)
      echo "  sudo dnf install nautilus-python ffmpeg zenity qemu-img \\"
      echo "    ImageMagick poppler-utils ghostscript p7zip zip unzip libarchive unrar zstd xz bzip2"
      ;;
    *)
      echo "  Arch:          sudo pacman -S --needed nautilus-python ffmpeg zenity qemu-img imagemagick poppler ghostscript p7zip zip unzip libarchive unrar zstd xz bzip2"
      echo "  Debian/Ubuntu: sudo apt install python3-nautilus ffmpeg zenity qemu-utils imagemagick poppler-utils ghostscript p7zip-full zip unzip libarchive-tools unrar zstd xz-utils bzip2"
      echo "  Fedora:        sudo dnf install nautilus-python ffmpeg zenity qemu-img ImageMagick poppler-utils ghostscript p7zip zip unzip libarchive unrar zstd xz bzip2"
      ;;
  esac
}

FAMILY="$(detect_family)"
echo "Detected distro family: $FAMILY"

missing_required=()
missing_optional=()
missing_image=()
missing_pdf=()
missing_archive=()

has_nautilus_python || missing_required+=("nautilus-python")
command -v ffmpeg >/dev/null 2>&1 || missing_required+=("ffmpeg")
command -v ffprobe >/dev/null 2>&1 || missing_required+=("ffprobe")
command -v zenity >/dev/null 2>&1 || missing_optional+=("zenity")
command -v qemu-img >/dev/null 2>&1 || missing_optional+=("qemu-img")

if ! command -v magick >/dev/null 2>&1 && ! command -v convert >/dev/null 2>&1; then
  missing_image+=("imagemagick")
fi

for tool in pdfunite pdfseparate pdftoppm pdftotext pdfimages pdftocairo gs; do
  command -v "$tool" >/dev/null 2>&1 || missing_pdf+=("$tool")
done

for tool in 7z zip unzip tar gzip xz zstd bzip2; do
  command -v "$tool" >/dev/null 2>&1 || missing_archive+=("$tool")
done
command -v unrar >/dev/null 2>&1 || missing_archive+=("unrar (RAR extraction)")

report_deps() {
  local required_ok=1
  local any_missing=0

  if [ "${#missing_required[@]}" -gt 0 ]; then
    echo "Missing REQUIRED dependencies: ${missing_required[*]}"
    required_ok=0
    any_missing=1
  else
    echo "All required dependencies found."
  fi

  if [ "${#missing_optional[@]}" -gt 0 ]; then
    echo "Missing optional dependencies: ${missing_optional[*]}"
    echo "  zenity   -> no progress/cancel/password dialogs"
    echo "  qemu-img -> no QEMU disk-image menu"
    any_missing=1
  fi

  if [ "${#missing_image[@]}" -gt 0 ]; then
    echo "Image Tools unavailable: missing ${missing_image[*]}"
    any_missing=1
  fi

  if [ "${#missing_pdf[@]}" -gt 0 ]; then
    echo "Some PDF Tools unavailable: missing ${missing_pdf[*]}"
    any_missing=1
  fi

  if [ "${#missing_archive[@]}" -gt 0 ]; then
    echo "Some Archive Tools unavailable: missing ${missing_archive[*]}"
    any_missing=1
  fi

  if [ "$any_missing" -eq 1 ]; then
    echo
    print_install_hint "$FAMILY"
  fi

  if [ "$required_ok" -eq 1 ]; then
    return 0
  fi
  return 1
}

if [ "$MODE" = "check" ]; then
  echo
  if report_deps; then
    exit 0
  fi
  exit 1
fi

if [ ! -d "$SRC" ]; then
  echo "error: extensions directory not found: $SRC" >&2
  exit 1
fi

for file in "${FILES[@]}"; do
  if [ ! -f "$SRC/$file" ]; then
    echo "error: missing $SRC/$file" >&2
    exit 1
  fi
done

mkdir -p "$DEST"

if [ "$LINK" -eq 1 ]; then
  for file in "${FILES[@]}"; do
    ln -sf "$SRC/$file" "$DEST/$file"
  done
  echo "Linked extensions into $DEST"
else
  for file in "${FILES[@]}"; do
    cp -f "$SRC/$file" "$DEST/$file"
  done
  echo "Copied extensions into $DEST"
fi

if command -v nautilus >/dev/null 2>&1; then
  nautilus -q 2>/dev/null || true
  echo "Nautilus reloaded (it restarts on next launch)."
else
  echo "nautilus not found; reload your file manager manually."
fi

echo
if report_deps; then
  echo "Done. Right-click video/audio for 'FFmpeg Tools', images for 'Image Tools', PDFs for 'PDF Tools', archives/folders for 'Archive Tools', or a disk image for 'QEMU Convert'."
  exit 0
fi

echo
echo "WARNING: required dependencies are missing; the extensions may not load."
echo "Install them with the command above, then run: nautilus -q"
exit 1
