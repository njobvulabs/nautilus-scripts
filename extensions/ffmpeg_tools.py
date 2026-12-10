import os
import shutil
import subprocess
import sys

from gi.repository import GObject, Nautilus

HELPER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ffmpeg_batch.py")

VIDEO_EXTS = (
    ".mp4",
    ".mkv",
    ".avi",
    ".webm",
    ".mov",
    ".flv",
    ".wmv",
    ".m4v",
    ".mpg",
    ".mpeg",
    ".ts",
    ".mts",
    ".m2ts",
    ".3gp",
    ".ogv",
    ".vob",
)

AUDIO_EXTS = (
    ".mp3",
    ".m4a",
    ".aac",
    ".flac",
    ".ogg",
    ".oga",
    ".opus",
    ".wav",
    ".wma",
    ".aiff",
    ".aif",
    ".alac",
    ".mka",
    ".ac3",
    ".dts",
)


def _kind(file):
    try:
        mime = (file.get_mime_type() or "").lower()
    except (AttributeError, TypeError):
        mime = ""
    if mime.startswith("video/"):
        return "video"
    if mime.startswith("audio/"):
        return "audio"
    name = file.get_name().lower()
    if name.endswith(VIDEO_EXTS):
        return "video"
    if name.endswith(AUDIO_EXTS):
        return "audio"
    return None


class FFmpegToolsExtension(GObject.GObject, Nautilus.MenuProvider):

  def get_file_items(self, files):
    if not shutil.which("ffmpeg"):
      return ()

    videos = []
    audios = []
    for file in files:
      kind = _kind(file)
      if kind == "video":
        videos.append(file)
      elif kind == "audio":
        audios.append(file)
    if not videos and not audios:
      return ()
    media = videos + audios

    main_item = Nautilus.MenuItem(
        name="FFmpegTools::Main",
        label="FFmpeg Tools",
        tip="FFmpeg media processing utilities",
    )
    main_menu = Nautilus.Menu()
    main_item.set_submenu(main_menu)

    if videos:
      self._build_video(main_menu, videos)
    self._build_audio(main_menu, media)
    if videos:
      self._build_legacy(main_menu, videos)

    return (main_item,)

  def _group(self, parent, name, label, tip):
    item = Nautilus.MenuItem(name=name, label=label, tip=tip)
    menu = Nautilus.Menu()
    item.set_submenu(menu)
    parent.append_item(item)
    return menu

  def _append(self, menu, name, label, tip, files, mode):
    item = Nautilus.MenuItem(name=name, label=label, tip=tip)
    item.connect("activate", self._launch, files, mode)
    menu.append_item(item)

  def _build_video(self, main_menu, videos):
    video_menu = self._group(
        main_menu, "FFmpegTools::Video", "Video", "Video conversion and editing"
    )

    size_menu = self._group(
        video_menu,
        "FFmpegTools::Video::Size",
        "Size & Quality",
        "Change resolution, compression, or scale",
    )
    for tag, label in [
        ("1080p", "Convert to 1080p (Full HD)"),
        ("720p", "Convert to 720p (HD)"),
        ("480p", "Convert to 480p (SD)"),
        ("compressed", "High Compression (Smaller File Size)"),
        ("fast", "Fast Transcode (Lower CPU Load)"),
    ]:
      self._append(
          size_menu,
          f"FFmpegTools::Video::Q_{tag}",
          label,
          f"Process as {label}",
          videos,
          f"quality:{tag}",
      )
    for pct in (25, 50, 75):
      self._append(
          size_menu,
          f"FFmpegTools::Video::R_{pct}",
          f"Scale to {pct}%",
          f"Resize to {pct} percent",
          videos,
          f"resize:{pct}",
      )

    convert_menu = self._group(
        video_menu,
        "FFmpegTools::Video::Convert",
        "Convert",
        "Re-encode or remux the container",
    )
    for tag, label, mode in [
        ("ToMp4", "Convert to MP4 (H.264)", "to:mp4"),
        ("ToMkv", "Convert to MKV (H.264)", "to:mkv"),
        ("ToWebm", "Convert to WebM (VP9)", "to:webm"),
        ("RemuxMp4", "Remux to MP4 (stream copy)", "copy:mp4"),
        ("RemuxMkv", "Remux to MKV (stream copy)", "copy:mkv"),
    ]:
      self._append(
          convert_menu,
          f"FFmpegTools::Video::{tag}",
          label,
          label,
          videos,
          mode,
      )

    motion_menu = self._group(
        video_menu,
        "FFmpegTools::Video::Motion",
        "Speed & Rotation",
        "Change playback speed, rotate, or flip",
    )
    for tag, label, mode in [
        ("Speed05", "Speed 0.5x", "speed:0.5"),
        ("Speed15", "Speed 1.5x", "speed:1.5"),
        ("Speed20", "Speed 2.0x", "speed:2.0"),
        ("Rotate90", "Rotate 90°", "rotate:90"),
        ("Rotate180", "Rotate 180°", "rotate:180"),
        ("Rotate270", "Rotate 270°", "rotate:270"),
        ("FlipH", "Flip Horizontal", "flip:h"),
        ("FlipV", "Flip Vertical", "flip:v"),
    ]:
      self._append(
          motion_menu,
          f"FFmpegTools::Video::{tag}",
          label,
          label,
          videos,
          mode,
      )

    frame_menu = self._group(
        video_menu,
        "FFmpegTools::Video::Frame",
        "Frame & Aspect",
        "Change frame rate or display aspect ratio",
    )
    for tag, label, mode in [
        ("Fps24", "Frame Rate 24 fps", "fps:24"),
        ("Fps30", "Frame Rate 30 fps", "fps:30"),
        ("Fps60", "Frame Rate 60 fps", "fps:60"),
        ("Aspect43", "Aspect Ratio 4:3", "aspect:4:3"),
        ("Aspect169", "Aspect Ratio 16:9", "aspect:16:9"),
        ("Aspect1610", "Aspect Ratio 16:10", "aspect:16:10"),
        ("Aspect11", "Aspect Ratio 1:1", "aspect:1:1"),
    ]:
      self._append(
          frame_menu,
          f"FFmpegTools::Video::{tag}",
          label,
          label,
          videos,
          mode,
      )

    gif_menu = self._group(
        video_menu,
        "FFmpegTools::Video::Gif",
        "GIF & Frames",
        "Export an animated GIF or PNG frames",
    )
    for tag, label, mode in [
        ("Gif5", "Export GIF (5 FPS)", "gif:5"),
        ("Gif10", "Export GIF (10 FPS)", "gif:10"),
        ("Gif12", "Export GIF (12 FPS)", "gif:12"),
        ("Frames1", "Export Frames (1 FPS)", "frames:1"),
        ("Frames5", "Export Frames (5 FPS)", "frames:5"),
        ("Frames10", "Export Frames (10 FPS)", "frames:10"),
    ]:
      self._append(
          gif_menu,
          f"FFmpegTools::Video::{tag}",
          label,
          label,
          videos,
          mode,
      )

    utils_menu = self._group(
        video_menu,
        "FFmpegTools::Video::Utils",
        "Utilities",
        "Quick video utilities",
    )
    for tag, label, mode in [
        ("Mute", "Remove Audio Track (Mute Video)", "mute"),
        ("Trim30", "Trim First 30 Seconds Preview", "trim30"),
    ]:
      self._append(
          utils_menu,
          f"FFmpegTools::Video::{tag}",
          label,
          label,
          videos,
          mode,
      )

  def _build_audio(self, main_menu, media):
    audio_menu = self._group(
        main_menu,
        "FFmpegTools::Audio",
        "Audio",
        "Extract or convert audio",
    )
    self._append(
        audio_menu,
        "FFmpegTools::Audio::Copy",
        "Copy Audio Stream (no re-encode)",
        "Keep the original audio stream without re-encoding",
        media,
        "audio_copy",
    )

    tiers = [
        ("48", "48 kbps (mono)"),
        ("192", "192 kbps (stereo)"),
        ("320", "320 kbps (stereo)"),
    ]
    for fmt, tag, label in [
        ("mp3", "Mp3", "MP3"),
        ("m4a", "Aac", "AAC"),
        ("ogg", "Ogg", "OGG (Vorbis)"),
        ("opus", "Opus", "OPUS"),
    ]:
      submenu = self._group(
          audio_menu,
          f"FFmpegTools::Audio::{tag}",
          label,
          f"Convert or extract {label} audio",
      )
      for tier, tier_label in tiers:
        self._append(
            submenu,
            f"FFmpegTools::Audio::{tag}{tier}",
            tier_label,
            f"Convert / extract {label} at {tier_label}",
            media,
            f"audio:{fmt}:{tier}",
        )

    lossless = self._group(
        audio_menu,
        "FFmpegTools::Audio::Lossless",
        "Lossless",
        "Convert or extract lossless audio",
    )
    for tag, label, mode in [
        ("Flac", "FLAC", "audio:flac"),
        ("Wav", "WAV (uncompressed)", "audio:wav"),
    ]:
      self._append(
          lossless,
          f"FFmpegTools::Audio::Lossless::{tag}",
          label,
          f"Convert / extract {label}",
          media,
          mode,
      )

  def _build_legacy(self, main_menu, videos):
    legacy_menu = self._group(
        main_menu,
        "FFmpegTools::Legacy",
        "Legacy / DVD Player",
        "Convert for old TV / DVD players (AVI · Xvid)",
    )
    self._append(
        legacy_menu,
        "FFmpegTools::Legacy::Avi",
        "Convert to AVI (Xvid, 640px, 25fps)",
        "Output a DVD-player-compatible AVI into a converted/ folder",
        videos,
        "legacy_avi",
    )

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
