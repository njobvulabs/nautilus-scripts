#!/usr/bin/env python3
import argparse
import os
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

AUDIO = {
    "mp3": ["-vn", "-acodec", "libmp3lame", "-ab", "320k"],
    "m4a": ["-vn", "-c:a", "aac", "-b:a", "192k"],
    "wav": ["-vn", "-c:a", "pcm_s16le"],
}

STATE = {"proc": None, "stop": False}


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
    base, ext = os.path.splitext(path)
    i = 1
    while os.path.exists(f"{base}_{i}{ext}"):
        i += 1
    return f"{base}_{i}{ext}"


def build_job(mode, src):
    base, ext = os.path.splitext(src)
    if mode.startswith("quality:"):
        tag = mode.split(":", 1)[1]
        return base + f"_{tag}.mp4", QUALITY[tag], None
    if mode.startswith("audio:"):
        out_ext = mode.split(":", 1)[1]
        return base + f".{out_ext}", AUDIO[out_ext], None
    if mode == "gif":
        return (
            base + ".gif",
            ["-vf", "fps=12,scale=480:-1:flags=lanczos"],
            None,
        )
    if mode == "remux_mp4":
        return base + "_remuxed.mp4", ["-c", "copy"], None
    if mode == "mute":
        return base + f"_muted{ext}", ["-an", "-vcodec", "copy"], None
    if mode == "trim30":
        return (
            base + f"_preview{ext}",
            ["-ss", "00:00:00", "-t", "00:00:30", "-c", "copy"],
            30.0,
        )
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
        return out, args, None
    raise ValueError(f"Unknown mode: {mode}")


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
    out, args, expected = build_job(mode, src)
    duration = expected if expected is not None else probe_duration(src)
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
        + args
        + [out, "-y"]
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
        try:
            os.remove(out)
        except OSError:
            pass
        return "cancelled", ""

    if proc.returncode != 0:
        return "error", err or f"ffmpeg failed on {name}"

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
                show_error(message)
    finally:
        zenity.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
