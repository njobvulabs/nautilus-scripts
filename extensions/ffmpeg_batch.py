#!/usr/bin/env python3
import argparse
import os
import shutil
import signal
import subprocess
import sys
import tempfile

QUALITY = {
    "1080p": ["-vf", "scale=-2:1080", "-c:v", "libx264", "-crf", "23"],
    "720p": ["-vf", "scale=-2:720", "-c:v", "libx264", "-crf", "23"],
    "480p": ["-vf", "scale=-2:480", "-c:v", "libx264", "-crf", "24"],
    "compressed": [
        "-c:v",
        "libx264",
        "-crf",
        "28",
        "-preset",
        "medium",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
    ],
    "fast": ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "25"],
}

AUDIO_CODEC = {
    "mp3": ["-c:a", "libmp3lame"],
    "m4a": ["-c:a", "aac"],
    "ogg": ["-c:a", "libvorbis"],
    "opus": ["-c:a", "libopus"],
}

AUDIO_DEFAULT_TIER = {
    "mp3": "320",
    "m4a": "192",
    "ogg": "192",
    "opus": "192",
}

AUDIO_NAME = {
    "mp3": "MP3",
    "m4a": "AAC",
    "ogg": "OGG",
    "opus": "OPUS",
}

AUDIO_EXT = {
    "aac": "m4a",
    "mp3": "mp3",
    "opus": "opus",
    "vorbis": "ogg",
    "flac": "flac",
    "ac3": "ac3",
    "eac3": "eac3",
    "dts": "dts",
    "alac": "m4a",
    "truehd": "mka",
}

MAP_AV = ["-map", "0:v:0?", "-map", "0:a:0?"]

STATE = {"proc": None, "stop": False}


class Job:
    def __init__(self, output, args, expected=None, temp_dir=None, final_dir=None):
        self.output = output
        self.args = args
        self.expected = expected
        self.temp_dir = temp_dir
        self.final_dir = final_dir


def _on_signal(signum, frame):
    STATE["stop"] = True
    proc = STATE["proc"]
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
        except OSError:
            pass


def unique_path(path):
    if not os.path.exists(path):
        return path
    root, ext = os.path.splitext(path)
    i = 1
    while os.path.exists(f"{root}_{i}{ext}"):
        i += 1
    return f"{root}_{i}{ext}"


def unique_dir(path):
    if not os.path.exists(path):
        return path
    i = 1
    while os.path.exists(f"{path}_{i}"):
        i += 1
    return f"{path}_{i}"


def output_for(src, suffix, ext):
    base = os.path.splitext(os.path.basename(src))[0]
    directory = os.path.dirname(src) or "."
    return unique_path(os.path.join(directory, f"{base}{suffix}{ext}"))


def _ffprobe(src, extra):
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", *extra, src],
            capture_output=True,
            text=True,
            timeout=30,
        )
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def probe_duration(src):
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=nk=1:nw=1",
                src,
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        return float(result.stdout.strip())
    except (ValueError, OSError, subprocess.SubprocessError):
        return None


def probe_streams(src):
    types = _ffprobe(
        src, ["-show_entries", "stream=codec_type", "-of", "csv=p=0"]
    )
    has_video = "video" in types.split()
    has_audio = "audio" in types.split()
    codec = None
    if has_audio:
        codec = _ffprobe(
            src,
            [
                "-select_streams",
                "a:0",
                "-show_entries",
                "stream=codec_name",
                "-of",
                "default=nk=1:nw=1",
            ],
        ) or None
    return has_video, has_audio, codec


def audio_copy_ext(codec):
    if codec and codec.startswith("pcm_"):
        return "wav"
    return AUDIO_EXT.get(codec or "", "mka")


def _encode_av():
    return [
        "-c:v",
        "libx264",
        "-crf",
        "23",
        "-preset",
        "medium",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
    ]


def build_job(mode, src):
    if mode == "legacy_avi":
        out_dir = os.path.join(os.path.dirname(src), "converted")
        os.makedirs(out_dir, exist_ok=True)
        name = os.path.splitext(os.path.basename(src))[0]
        out = unique_path(os.path.join(out_dir, name + ".avi"))
        args = [
            "-c:v",
            "mpeg4",
            "-vtag",
            "XVID",
            "-q:v",
            "5",
            "-vf",
            "scale=640:-2",
            "-pix_fmt",
            "yuv420p",
            "-r",
            "25",
            "-c:a",
            "libmp3lame",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-b:a",
            "192k",
        ]
        return Job(out, args)

    if mode.startswith("quality:"):
        tag = mode.split(":", 1)[1]
        return Job(
            output_for(src, f" ({tag})", ".mp4"),
            MAP_AV + QUALITY[tag],
        )

    if mode.startswith("resize:"):
        pct = int(mode.split(":", 1)[1])
        factor = pct / 100
        vf = f"scale=trunc(iw*{factor}/2)*2:-2"
        return Job(
            output_for(src, f" ({pct}%)", ".mp4"),
            MAP_AV + ["-vf", vf] + _encode_av(),
        )

    if mode.startswith("to:"):
        fmt = mode.split(":", 1)[1]
        if fmt == "webm":
            args = [
                "-c:v",
                "libvpx-vp9",
                "-crf",
                "32",
                "-b:v",
                "0",
                "-row-mt",
                "1",
                "-c:a",
                "libopus",
                "-b:a",
                "128k",
            ]
            suffix = " (VP9)"
        else:
            args = _encode_av()
            suffix = " (H.264)"
        return Job(output_for(src, suffix, f".{fmt}"), MAP_AV + args)

    if mode.startswith("copy:") or mode == "remux_mp4":
        fmt = "mp4" if mode == "remux_mp4" else mode.split(":", 1)[1]
        return Job(
            output_for(src, " (remuxed)", f".{fmt}"),
            MAP_AV + ["-c", "copy"],
        )

    if mode.startswith("speed:"):
        factor = float(mode.split(":", 1)[1])
        has_video, has_audio, _ = probe_streams(src)
        if not has_video:
            raise ValueError("No video stream found")
        graph = f"[0:v]setpts=PTS/{factor:g}[v]"
        maps = ["-map", "[v]"]
        if has_audio:
            graph += f";[0:a]atempo={factor:g}[a]"
            maps += ["-map", "[a]"]
        return Job(
            output_for(src, f" ({factor:g}x)", ".mp4"),
            ["-filter_complex", graph] + maps + _encode_av(),
        )

    if mode.startswith("rotate:"):
        deg = mode.split(":", 1)[1]
        vf = {
            "90": "transpose=1",
            "180": "hflip,vflip",
            "270": "transpose=2",
        }[deg]
        return Job(
            output_for(src, f" ({deg} deg)", ".mp4"),
            MAP_AV + ["-vf", vf] + _encode_av(),
        )

    if mode.startswith("flip:"):
        direction = mode.split(":", 1)[1]
        vf = "hflip" if direction == "h" else "vflip"
        label = "H" if direction == "h" else "V"
        return Job(
            output_for(src, f" (flipped {label})", ".mp4"),
            MAP_AV + ["-vf", vf] + _encode_av(),
        )

    if mode.startswith("fps:"):
        rate = mode.split(":", 1)[1]
        return Job(
            output_for(src, f" ({rate} fps)", ".mp4"),
            MAP_AV + ["-vf", f"fps={rate}"] + _encode_av(),
        )

    if mode.startswith("aspect:"):
        ratio = mode.split(":", 1)[1]
        _, ext = os.path.splitext(src)
        return Job(
            output_for(src, f" ({ratio})", ext),
            MAP_AV + ["-c", "copy", "-aspect", ratio],
        )

    if mode == "gif" or mode.startswith("gif:"):
        rate = mode.split(":", 1)[1] if ":" in mode else "12"
        vf = (
            f"fps={rate},scale=480:-1:flags=lanczos,"
            "split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse"
        )
        return Job(
            output_for(src, f" ({rate} FPS)", ".gif"),
            ["-vf", vf, "-loop", "0"],
        )

    if mode.startswith("frames:"):
        rate = mode.split(":", 1)[1]
        base = os.path.splitext(os.path.basename(src))[0]
        parent = os.path.dirname(src) or "."
        final_dir = unique_dir(os.path.join(parent, f"{base} (frames)"))
        temp_dir = tempfile.mkdtemp(prefix=".ffmpeg-frames-", dir=parent)
        pattern = os.path.join(temp_dir, "frame_%05d.png")
        return Job(
            pattern,
            ["-vf", f"fps={rate}", "-start_number", "1"],
            temp_dir=temp_dir,
            final_dir=final_dir,
        )

    if mode.startswith("audio:"):
        parts = mode.split(":")
        fmt = parts[1]
        tier = parts[2] if len(parts) > 2 else None
        if fmt == "wav":
            return Job(
                output_for(src, " (WAV)", ".wav"),
                ["-map", "0:a:0?", "-vn", "-c:a", "pcm_s16le"],
            )
        if fmt == "flac":
            return Job(
                output_for(src, " (FLAC)", ".flac"),
                ["-map", "0:a:0?", "-vn", "-c:a", "flac", "-ac", "2"],
            )
        if fmt not in AUDIO_CODEC:
            raise ValueError(f"Unknown audio format: {fmt}")
        if tier is None:
            tier = AUDIO_DEFAULT_TIER[fmt]
        if tier not in ("48", "192", "320"):
            raise ValueError(f"Unsupported bitrate: {tier}")
        channels = "1" if tier == "48" else "2"
        args = ["-map", "0:a:0?", "-vn"] + AUDIO_CODEC[fmt]
        args += ["-b:a", f"{tier}k", "-ac", channels]
        if fmt == "opus":
            args += ["-vbr", "on"]
        label = f" ({AUDIO_NAME[fmt]} {tier}k)"
        return Job(output_for(src, label, f".{fmt}"), args)

    if mode == "audio_copy":
        _, has_audio, codec = probe_streams(src)
        if not has_audio:
            raise ValueError("No audio stream found")
        ext = audio_copy_ext(codec)
        return Job(
            output_for(src, " (copy)", f".{ext}"),
            ["-map", "0:a:0?", "-vn", "-c:a", "copy"],
        )

    if mode == "mute":
        _, ext = os.path.splitext(src)
        return Job(
            output_for(src, " (no audio)", ext),
            ["-map", "0:v:0", "-c:v", "copy", "-an"],
        )

    if mode == "trim30":
        _, ext = os.path.splitext(src)
        return Job(
            output_for(src, " (30s preview)", ext),
            MAP_AV + ["-t", "00:00:30", "-c", "copy"],
            30.0,
        )

    raise ValueError(f"Unknown mode: {mode}")


def _cleanup_partial(job):
    if job.temp_dir:
        shutil.rmtree(job.temp_dir, ignore_errors=True)
        return
    try:
        os.remove(job.output)
    except OSError:
        pass


class Zenity:
    def __init__(self):
        self.proc = None
        self.cancelled = False
        try:
            self.proc = subprocess.Popen(
                [
                    "zenity",
                    "--progress",
                    "--title",
                    "FFmpeg Tools",
                    "--text",
                    "Starting…",
                    "--percentage",
                    "0",
                    "--auto-close",
                    "--width",
                    "420",
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
            )
        except OSError:
            self.proc = None

    def update(self, text, percent):
        if self.proc is None:
            return
        if self.proc.poll() is not None:
            self.cancelled = True
            return
        try:
            self.proc.stdin.write(f"# {text}\n")
            self.proc.stdin.write(f"{int(percent)}\n")
            self.proc.stdin.flush()
        except (BrokenPipeError, ValueError, OSError):
            self.cancelled = True

    def close(self):
        if self.proc is None:
            return
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=1)
        except subprocess.TimeoutExpired:
            try:
                self.proc.terminate()
            except OSError:
                pass


def show_error(text):
    try:
        subprocess.run(
            ["zenity", "--error", "--title", "FFmpeg Tools", "--text", text],
            timeout=300,
        )
    except (OSError, subprocess.SubprocessError):
        try:
            subprocess.run(["notify-send", "FFmpeg Tools", text], timeout=10)
        except (OSError, subprocess.SubprocessError):
            pass


def process_file(mode, src, index, total, zenity):
    try:
        job = build_job(mode, src)
    except (ValueError, KeyError, OSError) as exc:
        return "error", f"{os.path.basename(src)}: {exc}"

    duration = job.expected if job.expected is not None else probe_duration(src)
    name = os.path.basename(src)
    zenity.update(f"File {index} of {total}: {name}", 0)

    errfile = tempfile.TemporaryFile()
    cmd = (
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostats",
            "-progress",
            "pipe:1",
            "-i",
            src,
        ]
        + job.args
        + [job.output, "-y"]
    )

    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=errfile,
            text=True,
            start_new_session=True,
        )
    except OSError as exc:
        errfile.close()
        _cleanup_partial(job)
        return "error", f"Could not start ffmpeg: {exc}"

    STATE["proc"] = proc
    cancelled = False
    out_time = 0.0
    last_pct = -1

    try:
        while True:
            line = proc.stdout.readline()
            if not line:
                break
            if STATE["stop"] or zenity.cancelled:
                cancelled = True
                break
            if zenity.proc is not None and zenity.proc.poll() is not None:
                zenity.cancelled = True
                cancelled = True
                break

            line = line.strip()
            key, sep, val = line.partition("=")
            if not sep:
                continue
            if key in ("out_time_us", "out_time_ms"):
                try:
                    out_time = int(val) / 1_000_000
                except ValueError:
                    pass
            elif key == "progress" and val == "end":
                if duration and duration > 0:
                    zenity.update(f"File {index} of {total}: {name}", 100)
                break

            if duration and duration > 0:
                pct = min(99, int(out_time / duration * 100))
                if pct != last_pct:
                    last_pct = pct
                    zenity.update(
                        f"File {index} of {total}: {name} ({pct}%)", pct
                    )
    finally:
        if (cancelled or STATE["stop"]) and proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                proc.kill()
            except OSError:
                pass
            proc.wait()
        STATE["proc"] = None
        errfile.seek(0)
        err = errfile.read().decode("utf-8", "replace").strip()
        errfile.close()

    if cancelled or STATE["stop"]:
        _cleanup_partial(job)
        return "cancelled", ""

    if proc.returncode != 0:
        _cleanup_partial(job)
        return "error", err or f"ffmpeg failed on {name}"

    if job.temp_dir and job.final_dir:
        final_dir = job.final_dir
        if os.path.exists(final_dir):
            final_dir = unique_dir(final_dir)
        try:
            os.rename(job.temp_dir, final_dir)
        except OSError as exc:
            _cleanup_partial(job)
            return "error", f"{name}: could not finalize frames: {exc}"

    return "done", ""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", required=True)
    parser.add_argument("files", nargs="+")
    args = parser.parse_args()

    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)

    files = [f for f in args.files if os.path.isfile(f)]
    if not files:
        return 1

    zenity = Zenity()
    total = len(files)
    errors = []
    try:
        for index, src in enumerate(files, 1):
            if zenity.cancelled or STATE["stop"]:
                break
            status, message = process_file(
                args.mode, src, index, total, zenity
            )
            if status == "cancelled":
                break
            if status == "error":
                errors.append(message)
    finally:
        zenity.close()

    if errors:
        text = "\n\n".join(errors[:10])
        if len(errors) > 10:
            text += f"\n\n…and {len(errors) - 10} more."
        show_error(text)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
