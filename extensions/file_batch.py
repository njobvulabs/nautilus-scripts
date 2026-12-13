#!/usr/bin/env python3
import argparse
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

STATE = {"proc": None, "stop": False}

IMAGE_NAME = {
    "jpg": "JPG",
    "png": "PNG",
    "webp": "WebP",
    "avif": "AVIF",
    "heic": "HEIC",
    "jxl": "JXL",
    "tiff": "TIFF",
    "gif": "GIF",
    "pdf": "PDF",
}

ARCHIVE_SUFFIXES = (
    ".tar.gz",
    ".tar.xz",
    ".tar.zst",
    ".tar.bz2",
    ".tgz",
    ".txz",
    ".tzst",
    ".tbz2",
    ".7z",
    ".zip",
    ".rar",
    ".tar",
    ".gz",
    ".xz",
    ".zst",
    ".bz2",
    ".iso",
    ".cab",
    ".cpio",
    ".deb",
    ".rpm",
)

IMAGE_EXTS = (
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".avif",
    ".heic",
    ".heif",
    ".tif",
    ".tiff",
    ".gif",
    ".bmp",
    ".svg",
    ".jxl",
)


def _on_signal(signum, frame):
    STATE["stop"] = True
    proc = STATE["proc"]
    if proc is not None and proc.poll() is None:
        _terminate(proc)


def unique_path(path):
    if not os.path.exists(path):
        return path
    root, ext = os.path.splitext(path)
    i = 1
    while os.path.exists(f"{root}_{i}{ext}"):
        i += 1
    return f"{root}_{i}{ext}"


def unique_archive_path(path, fmt):
    suffix = f".{fmt}"
    if not os.path.exists(path):
        return path
    root = path[: -len(suffix)]
    i = 1
    while os.path.exists(f"{root}_{i}{suffix}"):
        i += 1
    return f"{root}_{i}{suffix}"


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


def archive_stem(path):
    name = os.path.basename(path)
    lower = name.lower()
    for suffix in sorted(ARCHIVE_SUFFIXES, key=len, reverse=True):
        if lower.endswith(suffix):
            return name[: -len(suffix)]
    return os.path.splitext(name)[0]


def _which(name):
    return shutil.which(name)


def _magick():
    path = _which("magick") or _which("convert")
    if not path:
        raise ValueError("ImageMagick is not installed")
    return path


def _ext(path):
    return os.path.splitext(path)[1].lower()


def _short_err(text):
    text = " ".join((text or "").split())
    return text[-500:] if len(text) > 500 else text


class Job:
    def __init__(
        self,
        cmd,
        cwd=None,
        output=None,
        temp_dir=None,
        final_dir=None,
        unwrap=False,
    ):
        self.cmd = cmd
        self.cwd = cwd
        self.output = output
        self.temp_dir = temp_dir
        self.final_dir = final_dir
        self.unwrap = unwrap


def _terminate(proc):
    if proc.poll() is not None:
        return
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except OSError:
        try:
            proc.terminate()
        except OSError:
            pass
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except OSError:
            try:
                proc.kill()
            except OSError:
                pass


def _cleanup(job):
    if job.temp_dir:
        shutil.rmtree(job.temp_dir, ignore_errors=True)
        return
    if job.output:
        try:
            os.remove(job.output)
        except OSError:
            pass


def _finalize(job):
    if job.temp_dir and job.final_dir:
        final = job.final_dir
        if os.path.exists(final):
            final = unique_dir(final)
        if job.unwrap:
            try:
                entries = os.listdir(job.temp_dir)
            except OSError:
                entries = []
            if len(entries) == 1:
                only = os.path.join(job.temp_dir, entries[0])
                if os.path.isdir(only):
                    if os.path.exists(final):
                        final = unique_dir(final)
                    shutil.move(only, final)
                    shutil.rmtree(job.temp_dir, ignore_errors=True)
                    return final
        os.rename(job.temp_dir, final)
        return final
    return job.output


class Zenity:
    def __init__(self, title, pulsate=False):
        self.proc = None
        self.cancelled = False
        self.pulsate = pulsate
        self.percent = 0
        mode = "--pulsate" if pulsate else "--progress"
        args = [
            "zenity",
            mode,
            "--title",
            title,
            "--text",
            "Starting…",
            "--auto-close",
            "--width",
            "420",
        ]
        if not pulsate:
            args += ["--percentage", "0"]
        try:
            self.proc = subprocess.Popen(
                args,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
            )
        except OSError:
            self.proc = None

    def update(self, text, percent=None):
        if percent is not None:
            self.percent = int(percent)
        if self.proc is None:
            return
        if self.proc.poll() is not None:
            self.cancelled = True
            return
        try:
            self.proc.stdin.write(f"# {text}\n")
            if not self.pulsate:
                self.proc.stdin.write(f"{self.percent}\n")
            self.proc.stdin.flush()
        except (BrokenPipeError, ValueError, OSError):
            self.cancelled = True

    def check(self):
        if self.proc is not None and self.proc.poll() is not None:
            self.cancelled = True
        return self.cancelled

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


def show_error(title, text):
    if _which("zenity"):
        try:
            subprocess.run(
                ["zenity", "--error", "--title", title, "--text", text],
                timeout=300,
            )
            return
        except (OSError, subprocess.SubprocessError):
            pass
    if _which("notify-send"):
        try:
            subprocess.run(["notify-send", title, text], timeout=10)
            return
        except (OSError, subprocess.SubprocessError):
            pass
    print(text, file=sys.stderr)


def prompt_password(title, text):
    if not _which("zenity"):
        return None
    try:
        result = subprocess.run(
            [
                "zenity",
                "--password",
                "--title",
                title,
                "--text",
                text,
            ],
            capture_output=True,
            text=True,
            timeout=300,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.rstrip("\n")


def _execute(cmd, cwd, zenity, text):
    if zenity is not None and text is not None:
        zenity.update(text)
    errfile = tempfile.TemporaryFile()
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=errfile,
            start_new_session=True,
        )
    except OSError as exc:
        errfile.close()
        return "error", str(exc)

    STATE["proc"] = proc
    cancelled = False
    try:
        while proc.poll() is None:
            if STATE["stop"] or (zenity is not None and zenity.check()):
                cancelled = True
                _terminate(proc)
                break
            time.sleep(0.1)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            _terminate(proc)
            proc.wait()
    finally:
        STATE["proc"] = None
        errfile.seek(0)
        err = errfile.read().decode("utf-8", "replace").strip()
        errfile.close()

    if cancelled or STATE["stop"]:
        return "cancelled", ""
    if proc.returncode != 0:
        return "error", err or "Command failed"
    return "done", ""


def run_job(job, zenity, text="", percent=None):
    if zenity is not None and text:
        zenity.update(text, percent)
    status, err = _execute(job.cmd, job.cwd, zenity, None)
    if status == "done":
        try:
            _finalize(job)
        except OSError as exc:
            _cleanup(job)
            return "error", f"Could not finalize output: {exc}"
        return "done", ""
    if status == "cancelled":
        _cleanup(job)
        return "cancelled", ""
    _cleanup(job)
    return "error", err


def build_image_job(mode, src):
    parts = mode.split(":")
    if len(parts) < 2:
        raise ValueError("Invalid image mode")
    action = parts[1]
    magick = _magick()

    if action == "to":
        if len(parts) < 3:
            raise ValueError("Missing target format")
        fmt = parts[2].lower()
        name = IMAGE_NAME.get(fmt, fmt.upper())
        out = output_for(src, f" ({name})", f".{fmt}")
        inp = src if fmt in ("gif", "tiff", "pdf") else f"{src}[0]"
        cmd = [magick, inp, "-auto-orient"]
        if fmt == "jpg":
            cmd += ["-background", "white", "-alpha", "remove", "-alpha", "off"]
        cmd.append(out)
        return Job(cmd, output=out)

    if action == "resize":
        if len(parts) < 3:
            raise ValueError("Missing resize percentage")
        pct = parts[2]
        out = output_for(src, f" ({pct}%)", _ext(src))
        return Job(
            [magick, src, "-auto-orient", "-resize", f"{pct}%", "+repage", out],
            output=out,
        )

    if action == "fit":
        if len(parts) < 3:
            raise ValueError("Missing fit size")
        size = parts[2]
        try:
            width, height = size.lower().split("x", 1)
            int(width)
            int(height)
        except ValueError:
            raise ValueError("Invalid fit size") from None
        out = output_for(src, f" (max {size})", _ext(src))
        return Job(
            [magick, src, "-auto-orient", "-resize", f"{width}x{height}>", out],
            output=out,
        )

    if action == "rotate":
        if len(parts) < 3 or parts[2] not in ("90", "180", "270"):
            raise ValueError("Invalid rotation")
        deg = parts[2]
        out = output_for(src, f" ({deg} deg)", _ext(src))
        return Job(
            [magick, src, "-auto-orient", "-rotate", deg, "+repage", out],
            output=out,
        )

    if action == "flip":
        if len(parts) < 3 or parts[2] not in ("h", "v"):
            raise ValueError("Invalid flip direction")
        direction = parts[2]
        op = "-flop" if direction == "h" else "-flip"
        out = output_for(src, f" (flipped {direction.upper()})", _ext(src))
        return Job([magick, src, "-auto-orient", op, out], output=out)

    if action == "strip":
        out = output_for(src, " (no metadata)", _ext(src))
        return Job([magick, src, "-auto-orient", "-strip", out], output=out)

    if action == "optimize":
        if len(parts) < 3 or parts[2] not in ("png", "webp"):
            raise ValueError("Invalid optimize format")
        fmt = parts[2]
        if fmt == "png":
            out = output_for(src, " (optimized)", ".png")
            return Job(
                [
                    magick,
                    src,
                    "-auto-orient",
                    "-strip",
                    "-define",
                    "png:compression-level=9",
                    out,
                ],
                output=out,
            )
        out = output_for(src, " (optimized)", ".webp")
        return Job(
            [
                magick,
                src,
                "-auto-orient",
                "-strip",
                "-quality",
                "82",
                "-define",
                "webp:method=6",
                out,
            ],
            output=out,
        )

    if action == "reduce":
        if len(parts) < 3:
            raise ValueError("Missing JPEG size target")
        kb = parts[2]
        out = output_for(src, f" ({kb}KB)", _ext(src))
        return Job(
            [
                magick,
                src,
                "-auto-orient",
                "-strip",
                "-define",
                f"jpeg:extent={kb}kb",
                out,
            ],
            output=out,
        )

    raise ValueError(f"Unknown image action: {action}")


def iso_to_image(mode, src):
    lower = os.path.basename(src).lower()
    if not lower.endswith(".iso"):
        raise ValueError(f"Not an ISO file: {src}")
    temp_dir = tempfile.mkdtemp(prefix=".iso-extract-", dir=os.path.dirname(src) or ".")
    Seven = shutil.which("7z") or shutil.which("bsdtar")
    if not Seven:
        raise ValueError("7z or bsdtar is required for ISO extraction")
    if Seven == "7z":
        cmd = [Seven, "x", "-y", f"-o{temp_dir}", "--", src]
    else:
        cmd = [Seven, "x", "-o", temp_dir, "--", src]
    job = Job(cmd, temp_dir=temp_dir, output=temp_dir)
    status, err = _execute(job.cmd, job.temp_dir, None)
    if status != "done":
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise ValueError(f"Failed to extract ISO: {err or 'unknown error'}")
    # Find the first image file in the extracted content
    extracted_files = []
    for root, dirs, files in os.walk(temp_dir):
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if ext in IMAGE_EXTS:
                extracted_files.append(os.path.join(root, f))
    if not extracted_files:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise ValueError("No image files found in ISO")
    # Use the first image found, convert if needed
    out = output_for(src, " (extracted)", ".png")
    if len(extracted_files) == 1:
        shutil.copy2(extracted_files[0], out)
    else:
        magick = _magick()
        cmd = [magick, extracted_files[0], "-auto-orient", out]
        errfile = tempfile.TemporaryFile()
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=errfile)
            proc.wait()
        except OSError:
            shutil.rmtree(temp_dir, ignore_errors=True)
            raise ValueError("ImageMagick failed to convert")
    return Job(output=out)


def image_to_iso(mode, files):
    if len(files) < 1:
        raise ValueError("At least one image file required")
    if len(files) == 1:
        src = files[0]
    else:
        src = files[0]
    fmt = mode.split(":")[2] if ":" in mode else "iso"
    out = output_for(src, " (ISO)", ".iso")
    img_ext = os.path.splitext(src)[1].lower()
    if img_ext not in IMAGE_EXTS:
        raise ValueError(f"Not an image file: {src}")
    Seven = shutil.which("7z")
    if not Seven:
        raise ValueError("7z is required for ISO creation")
    if len(files) == 1:
        cmd = [Seven, "a", "-tiso", out, src]
    else:
        arg = " ".join([os.path.basename(f) for f in files])
        cmd = [Seven, "a", "-tiso", out, "--", arg]
    job = Job(cmd, output=out)
    status, err = _execute(job.cmd, None, None)
    if status != "done":
        if os.path.exists(out):
            os.remove(out)
        raise ValueError(f"Failed to create ISO: {err or 'unknown error'}")
    return Job(output=out)


def build_image_combine(mode, files):
    parts = mode.split(":")
    if len(parts) < 3 or parts[2] not in ("pdf", "gif"):
        raise ValueError("Invalid combine format")
    kind = parts[2]
    paths = sorted(files, key=lambda path: os.path.basename(path).lower())
    magick = _magick()
    first = paths[0]
    if kind == "pdf":
        out = output_for(first, " (combined)", ".pdf")
        return Job([magick] + paths + ["-auto-orient", out], output=out)
    out = output_for(first, " (combined)", ".gif")
    return Job(
        [magick, "-delay", "100", "-loop", "0"] + paths + ["-auto-orient", out],
        output=out,
    )


def build_pdf_job(mode, src):
    parts = mode.split(":")
    if len(parts) < 2:
        raise ValueError("Invalid PDF mode")
    action = parts[1]
    base = os.path.splitext(os.path.basename(src))[0]
    parent = os.path.dirname(src) or "."

    if action == "split":
        tool = _which("pdfseparate")
        if not tool:
            raise ValueError("pdfseparate is not installed")
        temp_dir = tempfile.mkdtemp(prefix=".pdf-pages-", dir=parent)
        final_dir = unique_dir(os.path.join(parent, f"{base} (pages)"))
        pattern = os.path.join(temp_dir, "page-%04d.pdf")
        return Job([tool, src, pattern], temp_dir=temp_dir, final_dir=final_dir)

    if action in ("to_png", "to_jpg"):
        tool = _which("pdftoppm")
        if not tool:
            raise ValueError("pdftoppm is not installed")
        temp_dir = tempfile.mkdtemp(prefix=".pdf-pages-", dir=parent)
        final_dir = unique_dir(os.path.join(parent, f"{base} (pages)"))
        prefix = os.path.join(temp_dir, "page")
        if action == "to_png":
            cmd = [tool, "-png", "-r", "150", src, prefix]
        else:
            cmd = [tool, "-jpeg", "-jpegopt", "quality=90", "-r", "150", src, prefix]
        return Job(cmd, temp_dir=temp_dir, final_dir=final_dir)

    if action == "text":
        tool = _which("pdftotext")
        if not tool:
            raise ValueError("pdftotext is not installed")
        out = unique_path(os.path.join(parent, f"{base}.txt"))
        return Job([tool, "-layout", src, out], output=out)

    if action == "images":
        tool = _which("pdfimages")
        if not tool:
            raise ValueError("pdfimages is not installed")
        temp_dir = tempfile.mkdtemp(prefix=".pdf-images-", dir=parent)
        final_dir = unique_dir(os.path.join(parent, f"{base} (images)"))
        return Job(
            [tool, "-all", src, os.path.join(temp_dir, "img")],
            temp_dir=temp_dir,
            final_dir=final_dir,
        )

    if action == "compress":
        tool = _which("gs")
        if not tool:
            raise ValueError("Ghostscript is not installed")
        if len(parts) < 3 or parts[2] not in ("150", "300"):
            raise ValueError("Invalid compression level")
        dpi = parts[2]
        setting = "/ebook" if dpi == "150" else "/printer"
        out = output_for(src, f" ({dpi} dpi)", ".pdf")
        return Job(
            [
                tool,
                "-q",
                "-dNOPAUSE",
                "-dBATCH",
                "-dSAFER",
                "-sDEVICE=pdfwrite",
                f"-dPDFSETTINGS={setting}",
                f"-sOutputFile={out}",
                src,
            ],
            output=out,
        )

    if action == "rotate":
        tool = _which("gs")
        if not tool:
            raise ValueError("Ghostscript is not installed")
        if len(parts) < 3 or parts[2] not in ("90", "180", "270"):
            raise ValueError("Invalid rotation")
        deg = parts[2]
        orientation = {"90": "3", "180": "2", "270": "1"}[deg]
        out = output_for(src, f" ({deg} deg)", ".pdf")
        return Job(
            [
                tool,
                "-q",
                "-dNOPAUSE",
                "-dBATCH",
                "-dSAFER",
                "-sDEVICE=pdfwrite",
                f"-sOutputFile={out}",
                "-c",
                f"<</Orientation {orientation}>> setpagedevice",
                "-f",
                src,
            ],
            output=out,
        )

    if action == "page":
        tool = _which("pdftocairo")
        if not tool:
            raise ValueError("pdftocairo is not installed")
        if len(parts) < 3 or parts[2] not in ("a4", "letter"):
            raise ValueError("Invalid page size")
        paper = "A4" if parts[2] == "a4" else "letter"
        label = "A4" if parts[2] == "a4" else "Letter"
        out = output_for(src, f" ({label})", ".pdf")
        return Job([tool, "-pdf", "-paper", paper, src, out], output=out)

    raise ValueError(f"Unknown PDF action: {action}")


def build_pdf_combine(files):
    tool = _which("pdfunite")
    if not tool:
        raise ValueError("pdfunite is not installed")
    paths = sorted(files, key=lambda path: os.path.basename(path).lower())
    out = output_for(paths[0], " (combined)", ".pdf")
    return Job([tool] + paths + [out], output=out)


def _is_tar_name(name):
    return name.lower().endswith(
        (
            ".tar",
            ".tar.gz",
            ".tgz",
            ".tar.xz",
            ".txz",
            ".tar.bz2",
            ".tbz2",
            ".tar.zst",
            ".tzst",
        )
    )


def extract_cmd(src, temp_dir, password):
    name = os.path.basename(src)
    lower = name.lower()
    tar = _which("tar")

    if _is_tar_name(name):
        if tar:
            if lower.endswith((".tar.zst", ".tzst")):
                return [tar, "--zstd", "-xf", src, "-C", temp_dir]
            return [tar, "-xf", src, "-C", temp_dir]
        bsdtar = _which("bsdtar")
        if bsdtar:
            return [bsdtar, "-xf", src, "-C", temp_dir]
        raise ValueError("tar or bsdtar is required for tar archives")

    seven = _which("7z")
    if seven:
        cmd = [seven, "x", "-y", f"-o{temp_dir}"]
        if password is not None:
            cmd.append(f"-p{password}")
        cmd += ["--", src]
        return cmd

    if lower.endswith(".zip"):
        unzip = _which("unzip")
        if unzip:
            cmd = [unzip, "-o", "-q"]
            if password is not None:
                cmd += ["-P", password]
            cmd += [src, "-d", temp_dir]
            return cmd

    if lower.endswith(".rar"):
        unrar = _which("unrar")
        if unrar:
            cmd = [unrar, "x", "-o+"]
            if password is not None:
                cmd.append(f"-p{password}")
            cmd += [src, temp_dir + os.sep]
            return cmd

    bsdtar = _which("bsdtar")
    if bsdtar:
        return [bsdtar, "-xf", src, "-C", temp_dir]

    raise ValueError("No extractor is available for this archive")


def compress_cmd(fmt, src, out, password):
    clean = src.rstrip(os.sep) or src
    parent = os.path.dirname(clean) or "."
    base = os.path.basename(clean)
    if not base:
        raise ValueError("Invalid input path")
    arg = base if not base.startswith("-") else f"./{base}"

    seven = _which("7z")
    zipbin = _which("zip")
    tar = _which("tar")

    if fmt == "7z":
        if not seven:
            raise ValueError("7z is not installed")
        cmd = [seven, "a", "-t7z", "-mx=9", "-y"]
        if password is not None:
            cmd.append(f"-p{password}")
        cmd += [out, "--", arg]
        return cmd, parent

    if fmt == "zip":
        if seven:
            cmd = [seven, "a", "-tzip", "-mx=9", "-y"]
            if password is not None:
                cmd += ["-mem=AES256", f"-p{password}"]
            cmd += [out, "--", arg]
            return cmd, parent
        if zipbin:
            cmd = [zipbin, "-r", "-9"]
            if password is not None:
                cmd += ["-P", password]
            cmd += [out, arg]
            return cmd, parent
        raise ValueError("zip is not installed")

    if not tar:
        raise ValueError("tar is not installed")
    if fmt == "tar.gz":
        return [tar, "-czf", out, "--", arg], parent
    if fmt == "tar.xz":
        return [tar, "-cJf", out, "--", arg], parent
    if fmt == "tar.zst":
        return [tar, "--zstd", "-cf", out, "--", arg], parent
    raise ValueError(f"Unknown archive format: {fmt}")


def _password_error(text):
    lower = (text or "").lower()
    return any(
        marker in lower
        for marker in ("password", "encrypted", "break signaled")
    )


def handle_image(mode, files, zenity):
    parts = mode.split(":")
    action = parts[1] if len(parts) > 1 else ""
    if action == "combine":
        if len(files) < 2:
            return ["Select at least two images to combine"]
        try:
            job = build_image_combine(mode, files)
        except (ValueError, OSError) as exc:
            return [str(exc)]
        status, message = run_job(job, zenity, "Combining images…")
        if status == "cancelled":
            return []
        if status == "error":
            return [_short_err(message)]
        return []

    if action in ("iso-to-image",):
        if len(files) < 1:
            return ["Select an ISO file"]
        try:
            job = iso_to_image(mode, files[0])
        except (ValueError, OSError) as exc:
            return [str(exc)]
        status, message = run_job(job, zenity, "Extracting ISO…")
        if status == "cancelled":
            return []
        if status == "error":
            return [_short_err(message)]
        return []

    if action in ("image-to-iso",):
        if len(files) < 1:
            return ["Select an image file"]
        try:
            job = image_to_iso(mode, files)
        except (ValueError, OSError) as exc:
            return [str(exc)]
        status, message = run_job(job, zenity, "Creating ISO…")
        if status == "cancelled":
            return []
        if status == "error":
            return [_short_err(message)]
        return []

    total = len(files)
    errors = []
    for index, src in enumerate(files, 1):
        if zenity.cancelled or STATE["stop"]:
            break
        name = os.path.basename(src)
        percent = int((index - 1) * 100 / total)
        zenity.update(f"File {index} of {total}: {name}", percent)
        try:
            job = build_image_job(mode, src)
        except (ValueError, OSError) as exc:
            errors.append(f"{name}: {exc}")
            continue
        status, message = run_job(job, zenity, "")
        if status == "cancelled":
            break
        if status == "error":
            errors.append(f"{name}: {_short_err(message)}")
        zenity.update(f"File {index} of {total}: {name}", int(index * 100 / total))
    return errors


def handle_pdf(mode, files, zenity):
    parts = mode.split(":")
    action = parts[1] if len(parts) > 1 else ""
    if action == "combine":
        if len(files) < 2:
            return ["Select at least two PDFs to combine"]
        try:
            job = build_pdf_combine(files)
        except (ValueError, OSError) as exc:
            return [str(exc)]
        status, message = run_job(job, zenity, "Combining PDFs…")
        if status == "cancelled":
            return []
        if status == "error":
            return [_short_err(message)]
        return []

    total = len(files)
    errors = []
    for index, src in enumerate(files, 1):
        if zenity.cancelled or STATE["stop"]:
            break
        name = os.path.basename(src)
        percent = int((index - 1) * 100 / total)
        zenity.update(f"File {index} of {total}: {name}", percent)
        try:
            job = build_pdf_job(mode, src)
        except (ValueError, OSError) as exc:
            errors.append(f"{name}: {exc}")
            continue
        status, message = run_job(job, zenity, "")
        if status == "cancelled":
            break
        if status == "error":
            errors.append(f"{name}: {_short_err(message)}")
        zenity.update(f"File {index} of {total}: {name}", int(index * 100 / total))
    return errors


def handle_archive(mode, files, zenity):
    parts = mode.split(":")
    action = parts[1] if len(parts) > 1 else ""
    errors = []

    if action == "compress":
        if len(parts) < 3:
            return ["Missing archive format"]
        fmt = parts[2]
        needs_password = len(parts) > 3 and parts[3] == "pw"
        password = None
        if needs_password:
            if not _which("zenity"):
                return ["A password prompt requires zenity"]
            password = prompt_password(
                "Archive password",
                f"Password for the {fmt} archives",
            )
            if password is None:
                return []

        total = len(files)
        for index, src in enumerate(files, 1):
            if zenity.cancelled or STATE["stop"]:
                break
            clean = src.rstrip(os.sep) or src
            name = os.path.basename(clean)
            parent = os.path.dirname(clean) or "."
            base = os.path.basename(clean)
            out = unique_archive_path(os.path.join(parent, f"{base}.{fmt}"), fmt)
            percent = int((index - 1) * 100 / total)
            zenity.update(f"File {index} of {total}: {name}", percent)
            try:
                cmd, cwd = compress_cmd(fmt, src, out, password)
            except (ValueError, OSError) as exc:
                errors.append(f"{name}: {exc}")
                continue
            job = Job(cmd, cwd=cwd, output=out)
            status, message = run_job(job, zenity, "")
            if status == "cancelled":
                break
            if status == "error":
                errors.append(f"{name}: {_short_err(message)}")
            zenity.update(
                f"File {index} of {total}: {name}",
                int(index * 100 / total),
            )
        return errors

    if action == "extract":
        total = len(files)
        for index, src in enumerate(files, 1):
            if zenity.cancelled or STATE["stop"]:
                break
            name = os.path.basename(src)
            parent = os.path.dirname(src) or "."
            stem = archive_stem(src)
            final_dir = unique_dir(os.path.join(parent, stem))
            try:
                temp_dir = tempfile.mkdtemp(prefix=".extract-", dir=parent)
            except OSError as exc:
                errors.append(f"{name}: could not create temporary folder: {exc}")
                continue
            percent = int((index - 1) * 100 / total)
            zenity.update(f"File {index} of {total}: {name}", percent)
            try:
                cmd = extract_cmd(src, temp_dir, None)
            except (ValueError, OSError) as exc:
                shutil.rmtree(temp_dir, ignore_errors=True)
                errors.append(f"{name}: {exc}")
                continue

            job = Job(
                cmd,
                temp_dir=temp_dir,
                final_dir=final_dir,
                unwrap=True,
            )
            status, message = run_job(job, zenity, "")
            if status == "error" and _password_error(message):
                if not _which("zenity"):
                    errors.append(
                        f"{name}: encrypted archive requires zenity "
                        "for the password prompt"
                    )
                    continue
                password = prompt_password(
                    "Archive password",
                    f"Password for {name}",
                )
                if password is None:
                    break
                try:
                    temp_dir = tempfile.mkdtemp(prefix=".extract-", dir=parent)
                except OSError as exc:
                    errors.append(
                        f"{name}: could not create temporary folder: {exc}"
                    )
                    continue
                try:
                    cmd = extract_cmd(src, temp_dir, password)
                except (ValueError, OSError) as exc:
                    shutil.rmtree(temp_dir, ignore_errors=True)
                    errors.append(f"{name}: {exc}")
                    continue
                job = Job(
                    cmd,
                    temp_dir=temp_dir,
                    final_dir=final_dir,
                    unwrap=True,
                )
                status, message = run_job(
                    job,
                    zenity,
                    f"Retrying {name} with password…",
                )
            if status == "cancelled":
                break
            if status == "error":
                errors.append(f"{name}: {_short_err(message)}")
            zenity.update(
                f"File {index} of {total}: {name}",
                int(index * 100 / total),
            )
        return errors

    return [f"Unknown archive action: {action}"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", required=True)
    parser.add_argument("files", nargs="+")
    args = parser.parse_args()

    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)

    category = args.mode.split(":", 1)[0]
    if category == "archive":
        files = [
            path
            for path in args.files
            if os.path.isfile(path) or os.path.isdir(path)
        ]
    else:
        files = [path for path in args.files if os.path.isfile(path)]
    if not files:
        return 1

    titles = {
        "image": "Image Tools",
        "pdf": "PDF Tools",
        "archive": "Archive Tools",
    }
    title = titles.get(category, "File Tools")
    single = (
        (category == "image" and args.mode.startswith("image:combine"))
        or (category == "pdf" and args.mode.startswith("pdf:combine"))
    )
    zenity = Zenity(title, pulsate=single or len(files) == 1)

    try:
        if category == "image":
            errors = handle_image(args.mode, files, zenity)
        elif category == "pdf":
            errors = handle_pdf(args.mode, files, zenity)
        elif category == "archive":
            errors = handle_archive(args.mode, files, zenity)
        else:
            errors = [f"Unknown category: {category}"]
    finally:
        zenity.close()

    if errors:
        text = "\n\n".join(errors[:10])
        if len(errors) > 10:
            text += f"\n\n…and {len(errors) - 10} more."
        show_error(title, text)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
