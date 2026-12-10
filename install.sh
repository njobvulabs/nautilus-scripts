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
FILES=(ffmpeg_tools.py ffmpeg_batch.py qemu_convert.py)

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
      echo "  sudo pacman -S --needed nautilus-python ffmpeg zenity qemu-img"
      ;;
    debian)
      echo "  sudo apt install python3-nautilus ffmpeg zenity qemu-utils"
      ;;
    fedora)
      echo "  sudo dnf install nautilus-python ffmpeg zenity qemu-img"
      ;;
    *)
      echo "  Arch:          sudo pacman -S --needed nautilus-python ffmpeg zenity qemu-img"
      echo "  Debian/Ubuntu: sudo apt install python3-nautilus ffmpeg zenity qemu-utils"
      echo "  Fedora:        sudo dnf install nautilus-python ffmpeg zenity qemu-img"
      ;;
  esac
}

FAMILY="$(detect_family)"
echo "Detected distro family: $FAMILY"

missing_required=()
missing_optional=()

has_nautilus_python || missing_required+=("nautilus-python")
command -v ffmpeg >/dev/null 2>&1 || missing_required+=("ffmpeg")
command -v ffprobe >/dev/null 2>&1 || missing_required+=("ffprobe")
command -v zenity >/dev/null 2>&1 || missing_optional+=("zenity")
command -v qemu-img >/dev/null 2>&1 || missing_optional+=("qemu-img")

report_deps() {
  if [ "${#missing_required[@]}" -eq 0 ] && [ "${#missing_optional[@]}" -eq 0 ]; then
    echo "All dependencies found."
    return 0
  fi
  if [ "${#missing_required[@]}" -gt 0 ]; then
    echo "Missing REQUIRED dependencies: ${missing_required[*]}"
  fi
  if [ "${#missing_optional[@]}" -gt 0 ]; then
    echo "Missing OPTIONAL dependencies: ${missing_optional[*]}"
    echo "  zenity   -> no progress/cancel dialog"
    echo "  qemu-img -> no QEMU disk-image menu"
  fi
  echo
  print_install_hint "$FAMILY"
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
  echo "Done. Right-click selected video/audio files for 'FFmpeg Tools' or a disk image for 'QEMU Convert'."
  exit 0
fi

echo
echo "WARNING: required dependencies are missing; the extensions may not load."
echo "Install them with the command above, then run: nautilus -q"
exit 1
