# nautilus-scripts

Nautilus (GNOME Files) Python extensions and helper scripts, packaged for easy
installation. Right-click your selected files to convert video, extract audio,
and convert virtual disk images — no terminal needed.

## Features

### FFmpeg Tools (video/audio)

- **Video: Size & Quality** — transcode to 1080p / 720p / 480p, high
  compression, fast low-CPU preset, or scale to 25% / 50% / 75%.
- **Video: Convert** — re-encode to MP4 (H.264), MKV (H.264), or WebM (VP9),
  or remux to MP4 / MKV without re-encoding.
- **Video: Speed & Rotation** — speed 0.5x / 1.5x / 2.0x, rotate 90° / 180° /
  270°, or flip horizontally / vertically.
- **Video: Frame & Aspect** — frame rate 24 / 30 / 60 fps, or set a 4:3 /
  16:9 / 16:10 / 1:1 display aspect ratio (stream copy).
- **Video: GIF & Frames** — palette-optimized animated GIF at 5 / 10 / 12 fps,
  or export PNG frames at 1 / 5 / 10 fps.
- **Video: Utilities** — remove the audio track, or trim a 30-second preview.
- **Audio** — copy the original audio stream without re-encoding, or convert /
  extract to MP3 (320 kbps), AAC (`.m4a`), or uncompressed WAV. Works on both
  video and audio-only files.
- **Legacy / DVD Player** — convert to an old-player-friendly AVI
  (`MPEG-4/Xvid`, 640px wide, 25 fps, MP3 stereo) written to a `converted/`
  folder next to each source file.

The menu adapts to the selection: video files get the full Video menu, while
audio-only selections get just the Audio actions.

Outputs are written beside each source with a descriptive suffix (for example
`clip (720p).mp4`, `clip (no audio).mkv`, `clip (2x).mp4`). Existing files are
never overwritten — a `_1`, `_2`, … suffix is added instead. Exported frames go
into a `clip (frames)/` folder.

All conversions show a **zenity progress window with a Cancel button**. A
single window tracks the whole batch; cancelling stops ffmpeg and removes the
half-written output file or frames folder. Failures are collected and shown in
one summary dialog at the end.

### QEMU Convert (disk images)

Convert virtual disk images between Qcow2 (KVM), VDI (VirtualBox), and raw
IMG formats using `qemu-img`.

## Requirements

| Dependency        | Required | Used for                          |
| ----------------- | -------- | --------------------------------- |
| `nautilus-python` | yes      | loading the extensions            |
| `ffmpeg`          | yes      | video/audio conversion            |
| `ffprobe`         | yes      | progress percentage               |
| `zenity`          | no       | progress / cancel / error dialogs |
| `qemu-img`        | no       | virtual disk conversion           |

Install commands by distribution:

```bash
# Arch / Manjaro
sudo pacman -S --needed nautilus-python ffmpeg zenity qemu-img

# Debian / Ubuntu
sudo apt install python3-nautilus ffmpeg zenity qemu-utils

# Fedora
sudo dnf install nautilus-python ffmpeg zenity qemu-img
```

## Install

```bash
git clone https://github.com/njobvulabs/nautilus-scripts.git
cd nautilus-scripts
./install.sh
```

The script copies `extensions/*.py` into
`${XDG_DATA_HOME:-$HOME/.local/share}/nautilus-python/extensions` and reloads
Nautilus.

It detects your distribution family (Arch/Debian/Fedora), checks for the
required and optional dependencies, and prints the correct install command if
anything is missing. If a required dependency is missing it still installs the
files but exits with a non-zero status.

To check dependencies without installing anything:

```bash
./install.sh --check
```

### Development install

To edit the scripts in the clone and have changes picked up, symlink instead of
copying:

```bash
./install.sh --link
```

Then after editing, reload with `nautilus -q`.

## Usage

1. Open Nautilus and select one or more video or audio files (or a disk image).
2. Right-click and choose **FFmpeg Tools** or **QEMU Convert**.
3. Pick an action. Only files compatible with that action are processed.

Legacy AVI conversion writes results to a `converted/` subfolder next to each
source file. All other FFmpeg outputs are written beside the source with a
descriptive suffix, and never overwrite existing files (collisions get `_1`,
`_2`, …).

## Uninstall

```bash
./uninstall.sh
```

## Compatibility

Targets `nautilus-python` 4.x / Nautilus 43+ (menu providers use the
`get_file_items(self, files)` signature).

## Troubleshooting

- **Menu does not appear** — make sure `nautilus-python` is installed, then run
  `nautilus -q` and reopen Files. Load errors can be inspected with
  `NAUTILUS_PYTHON_DEBUG=misc nautilus`.
- **`Namespace Nautilus not available` / extension fails to load** — the
  `nautilus-python` version is out of sync with Nautilus. Upgrade the package
  (requires Nautilus >= 43), then `nautilus -q`.
- **No progress window or Cancel button** — `zenity` is not installed; the
  conversion still runs without a dialog.
- **No QEMU menu** — `qemu-img` is not installed.

## Acknowledgements

The action set and several ffmpeg recipes were inspired by
[cfgnunes/nautilus-scripts](https://github.com/cfgnunes/nautilus-scripts)
(MIT), a large collection of Nautilus scripts. This project reimplements the
ideas as a Python extension with integrated progress and cancellation.

## License

[MIT](LICENSE)
