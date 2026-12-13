# nautilus-scripts

Nautilus (GNOME Files) Python extensions and helper scripts, packaged for easy
installation. Right-click selected files to convert media, edit images, work
with PDFs, create or extract archives, and convert virtual disk images — no
terminal needed.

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
- **Audio** — copy the original audio stream, or convert / extract:
  - MP3, AAC (`.m4a`), OGG (Vorbis), and OPUS at **48 kbps (mono)**,
    **192 kbps (stereo)**, or **320 kbps (stereo)**.
  - FLAC lossless (stereo), or uncompressed WAV.
  - Works on both video and audio-only files.
- **Legacy / DVD Player** — convert to an old-player-friendly AVI
  (`MPEG-4/Xvid`, 640px wide, 25 fps, MP3 stereo) written to a `converted/`
  folder next to each source file.

### Image Tools

- **Convert** — JPG, PNG, WebP, AVIF, HEIC, JXL, TIFF, GIF, or PDF.
- **Resize** — scale to 25% / 50% / 75%, or shrink to fit within
  1920×1080, 1080×1080, or 512×512.
- **Rotate & Flip** — rotate 90° / 180° / 270°, or flip horizontally /
  vertically.
- **Optimize** — strip metadata (after applying orientation), recompress PNG,
  recompress WebP, or reduce JPEGs to roughly 500 KB / 1000 KB.
- **Combine** — combine two or more images (sorted by name) into a PDF or an
  animated GIF.
- **ISO to Image** — extract and convert images from an ISO file to PNG.
- **Image to ISO** — create an ISO9660 image from selected image files.

Conversions use ImageMagick’s first frame for still-image targets; GIF, TIFF,
and PDF targets preserve multi-frame input where ImageMagick supports it.
Image Tools appear only when ImageMagick (`magick` or `convert`) is installed.
ISO conversion requires 7-Zip (`7z`).

### PDF Tools

- **Organize** — combine two or more PDFs (sorted by name), or split every
  page into its own PDF.
- **Convert** — export pages to PNG or JPG at 150 dpi, extract text with the
  original layout, or extract embedded images.
- **Optimize & Transform** — reduce to 150 dpi (ebook) or 300 dpi (print),
  rotate every page 90° / 180° / 270°, or fit pages to A4 / US Letter.

PDF Tools are PDF-only. They use poppler utilities plus Ghostscript; there is
no OCR, Office conversion, or PDF encryption/decryption. Each action is shown
only when its tool is installed. Page-size fitting uses `pdftocairo` so the
output keeps a consistent paper size; rotation and compression use Ghostscript.

### Archive Tools

- **Compress** — create one archive per selected file or folder:
  - 7z, ZIP, tar.gz, tar.xz, or tar.zst.
  - 7z and ZIP can be password-protected (prompted with zenity).
- **Extract** — extract each archive into a new folder named after the archive.
  - Supports 7z, ZIP, RAR, tar, tar.gz/tgz, tar.xz/txz, tar.zst/tzst,
    tar.bz2/tbz2, gz, xz, zst, bz2, ISO, CAB, CPIO, DEB, and RPM depending on
    the installed tools.
  - Encrypted 7z and ZIP archives prompt for a password.
  - If an archive contains a single top-level directory, that directory is
    unwrapped, so extracting `Photos.7z` produces `Photos/` directly instead
    of `Photos/Photos/`.

Folders are archived as themselves: selecting `Photos/` and choosing
“Compress to 7z” creates `Photos.7z` beside the folder. Archive Tools appear
only when a suitable compressor or extractor is installed.

### QEMU Convert (disk images)

Convert virtual disk images between Qcow2 (KVM), VDI (VirtualBox), raw
IMG formats, and ISO files using `qemu-img`.

## Behavior

The menus adapt to the selection and the installed tools:

- Video/audio selections get **FFmpeg Tools**; audio-only selections get the
  Audio actions.
- Images get **Image Tools**, PDFs get **PDF Tools**, and archives or folders
  get **Archive Tools**.
- A submenu or action is hidden when its required tool is missing.

Outputs are written beside each source with a descriptive suffix, for example:

- `clip (720p).mp4`, `clip (MP3 320k).mp3`, `clip (FLAC).flac`
- `photo (WebP).webp`, `photo (50%).png`, `photo (max 512x512).png`,
  `photo (no metadata).jpg`, `photo (500KB).jpg`
- `doc (combined).pdf`, `doc (150 dpi).pdf`, `doc (90 deg).pdf`,
  `doc (A4).pdf`, `doc.txt`
- `Photos.7z`, `Photos.tar.zst`

Existing files are never overwritten — a `_1`, `_2`, … suffix is added
instead. Multi-file PDF exports and frame/image extraction write into folders
such as `doc (pages)/`, `doc (images)/`, and `clip (frames)/`.

All operations show a **zenity progress window with a Cancel button** when
zenity is installed. A single window tracks the whole batch; cancelling stops
the active command and removes the half-written output file or temporary
folder. Failures are collected and shown in one summary dialog at the end.

## Requirements

| Dependency | Required | Used for |
| ---------- | -------- | -------- |
| `nautilus-python` | yes | loading the extensions |
| `ffmpeg` | yes | video/audio conversion |
| `ffprobe` | yes | ffmpeg progress percentage |
| `zenity` | no | progress / cancel / password / error dialogs |
| `qemu-img` | no | virtual disk conversion |
| ImageMagick (`magick` or `convert`) | no | Image Tools |
| poppler (`pdfunite`, `pdfseparate`, `pdftoppm`, `pdftotext`, `pdfimages`, `pdftocairo`) | no | PDF Tools |
| Ghostscript (`gs`) | no | PDF compression and rotation |
| 7-Zip (`7z`), `zip`, `unzip` | no | 7z/ZIP compression and extraction |
| `tar` + `gzip` / `xz` / `zstd` / `bzip2` | no | tar-family archives |
| `libarchive` (`bsdtar`), `unrar` | no | additional archive extraction |

If a required dependency is missing, the extension files are still installed,
but `install.sh` exits with a non-zero status. Missing optional tools hide only
the related menu or actions.

Install commands by distribution:

```bash
# Arch / Manjaro
sudo pacman -S --needed nautilus-python ffmpeg zenity qemu-img \
  imagemagick poppler ghostscript p7zip zip unzip libarchive unrar zstd xz bzip2

# Debian / Ubuntu
sudo apt install python3-nautilus ffmpeg zenity qemu-utils \
  imagemagick poppler-utils ghostscript p7zip-full zip unzip \
  libarchive-tools unrar zstd xz-utils bzip2

# Fedora
sudo dnf install nautilus-python ffmpeg zenity qemu-img \
  ImageMagick poppler-utils ghostscript p7zip zip unzip \
  libarchive unrar zstd xz bzip2
```

ImageMagick distributions sometimes disable PDF writing through a security
policy. If Image Tools cannot create PDFs, check
`/etc/ImageMagick-*/policy.xml` and allow the `PDF` coder, or use PDF Tools for
PDF output.

## Install

```bash
git clone https://github.com/njobvulabs/nautilus-scripts.git
cd nautilus-scripts
./install.sh
```

The script copies the extension modules into
`${XDG_DATA_HOME:-$HOME/.local/share}/nautilus-python/extensions` and reloads
Nautilus.

It detects your distribution family (Arch/Debian/Fedora), checks for the
required and optional dependencies, and prints the correct install command if
anything is missing.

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

1. Open Nautilus and select files, folders, PDFs, archives, or a disk image.
2. Right-click and choose **FFmpeg Tools**, **Image Tools**, **PDF Tools**,
   **Archive Tools**, or **QEMU Convert**.
3. Pick an action. Only compatible files are processed.

Examples:

- Select a video and choose **FFmpeg Tools → Audio → MP3 → 192 kbps** to
  extract the audio track.
- Select several images and choose **Image Tools → Combine → Combine into PDF**.
- Select a PDF and choose **PDF Tools → Optimize & Transform → Fit to A4**.
- Select a folder and choose **Archive Tools → Compress → Compress to tar.zst**.
- Select an archive and choose **Archive Tools → Extract → Extract to New
  Folder**.
- Select an ISO file and choose **Image Tools → ISO to Image** to extract images.
- Select one or more images and choose **Image Tools → Image to ISO** to create an ISO.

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
  `NAUTILUS_PYTHON_DEBUG=misc nautilus`. Run `./install.sh --check` to see
  missing tools.
- **`Namespace Nautilus not available` / extension fails to load** — the
  `nautilus-python` version is out of sync with Nautilus. Upgrade the package
  (requires Nautilus >= 43), then `nautilus -q`.
- **Image Tools missing** — install ImageMagick (`magick` or `convert`).
  AVIF/HEIC/JXL support depends on the ImageMagick build and its delegates.
- **PDF Tools missing or incomplete** — install poppler utilities. PDF
  compression and rotation also require Ghostscript; A4/Letter fitting
  requires `pdftocairo`.
- **Some archive formats are unavailable** — install the matching tool:
  `7z` for most formats, `zip`/`unzip` for ZIP, `tar` plus `gzip`/`xz`/`zstd`/
  `bzip2` for tar-family archives, and `unrar` for RAR.
- **No password prompt** — password prompts use zenity. Install it to create
  or open encrypted 7z/ZIP archives.
- **No progress window or Cancel button** — `zenity` is not installed; the
  operation still runs without a dialog.
- **No QEMU menu** — `qemu-img` is not installed.

## Acknowledgements

The action set and several ffmpeg recipes were inspired by
[cfgnunes/nautilus-scripts](https://github.com/cfgnunes/nautilus-scripts)
(MIT), a large collection of Nautilus scripts. This project reimplements the
ideas as a Python extension with integrated progress and cancellation.

## License

[MIT](LICENSE)
