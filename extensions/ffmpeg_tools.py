import os
import shutil
import subprocess
import sys

from gi.repository import GObject, Nautilus

HELPER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ffmpeg_batch.py")


class FFmpegToolsExtension(GObject.GObject, Nautilus.MenuProvider):

  def get_file_items(self, files):
    video_exts = (
        ".mp4",
        ".mkv",
        ".avi",
        ".webm",
        ".mov",
        ".flv",
        ".wmv",
        ".m4v",
    )
    media_files = [
        f for f in files if f.get_name().lower().endswith(video_exts)
    ]
    if not media_files:
      return ()

    # Main Top-Level Menu
    main_item = Nautilus.MenuItem(
        name="FFmpegTools::Main",
        label="FFmpeg Tools",
        tip="FFmpeg media processing utilities",
    )
    main_menu = Nautilus.Menu()
    main_item.set_submenu(main_menu)

    # -------------------------------------------------------------
    # Submenu 1: Video Quality & Resolution Scaling
    # -------------------------------------------------------------
    quality_item = Nautilus.MenuItem(
        name="FFmpegTools::Quality",
        label="Video Quality & Scaling",
        tip="Change resolution or compression presets",
    )
    quality_menu = Nautilus.Menu()
    quality_item.set_submenu(quality_menu)

    q_options = [
        ("Convert to 1080p (Full HD)", "1080p"),
        ("Convert to 720p (HD)", "720p"),
        ("Convert to 480p (SD)", "480p"),
        ("High Compression (Smaller File Size)", "compressed"),
        ("Fast Transcode (Lower CPU Load)", "fast"),
    ]

    for label, tag in q_options:
      sub = Nautilus.MenuItem(
          name=f"FFmpegTools::Q_{tag}", label=label, tip=f"Process as {label}"
      )
      sub.connect(
          "activate", self._launch, media_files, f"quality:{tag}"
      )
      quality_menu.append_item(sub)

    main_menu.append_item(quality_item)

    # -------------------------------------------------------------
    # Submenu 2: Audio Extraction
    # -------------------------------------------------------------
    audio_item = Nautilus.MenuItem(
        name="FFmpegTools::Audio",
        label="Extract Audio Track",
        tip="Extract audio into various formats",
    )
    audio_menu = Nautilus.Menu()
    audio_item.set_submenu(audio_menu)

    a_options = [
        ("Extract MP3 (High Quality 320kbps)", "mp3"),
        ("Extract AAC", "m4a"),
        ("Extract Uncompressed WAV", "wav"),
    ]

    for label, ext in a_options:
      sub = Nautilus.MenuItem(
          name=f"FFmpegTools::A_{ext}", label=label, tip=f"Extract to .{ext}"
      )
      sub.connect(
          "activate", self._launch, media_files, f"audio:{ext}"
      )
      audio_menu.append_item(sub)

    main_menu.append_item(audio_item)

    # -------------------------------------------------------------
    # Submenu 3: Quick Utilities
    # -------------------------------------------------------------
    util_item = Nautilus.MenuItem(
        name="FFmpegTools::Utils",
        label="Quick Utilities",
        tip="Video utility shortcuts",
    )
    util_menu = Nautilus.Menu()
    util_item.set_submenu(util_menu)

    u_options = [
        ("Convert to Animated GIF", "gif"),
        ("Remux to MP4 Container (Fast)", "remux_mp4"),
        ("Remove Audio Track (Mute Video)", "mute"),
        ("Trim First 30 Seconds Preview", "trim30"),
    ]

    for label, tag in u_options:
      sub = Nautilus.MenuItem(
          name=f"FFmpegTools::U_{tag}", label=label, tip=f"Run {label}"
      )
      sub.connect("activate", self._launch, media_files, tag)
      util_menu.append_item(sub)

    main_menu.append_item(util_item)

    # -------------------------------------------------------------
    # Submenu 4: Legacy TV / DVD Player Compatibility
    # -------------------------------------------------------------
    legacy_item = Nautilus.MenuItem(
        name="FFmpegTools::Legacy",
        label="Legacy / DVD Player",
        tip="Convert for old TV / DVD players (AVI · Xvid)",
    )
    legacy_menu = Nautilus.Menu()
    legacy_item.set_submenu(legacy_menu)

    legacy_sub = Nautilus.MenuItem(
        name="FFmpegTools::LegacyAvi",
        label="Convert to AVI (Xvid, 640px, 25fps)",
        tip="Output a DVD-player-compatible AVI into a converted/ folder",
    )
    legacy_sub.connect("activate", self._launch, media_files, "legacy_avi")
    legacy_menu.append_item(legacy_sub)

    main_menu.append_item(legacy_item)

    return (main_item,)

  # --- Handler ---
  def _launch(self, menu, files, mode):
    if not shutil.which("ffmpeg"):
      return
    paths = [f.get_location().get_path() for f in files]
    paths = [p for p in paths if p and os.path.isfile(p)]
    if not paths:
      return
    subprocess.Popen(
        [sys.executable, HELPER, "--mode", mode, "--", *paths],
        start_new_session=True,
    )
