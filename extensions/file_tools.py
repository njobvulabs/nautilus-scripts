import os
import shutil
import subprocess
import sys

from gi.repository import GObject, Nautilus

HELPER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "file_batch.py")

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

ARCHIVE_EXTS = (
    ".7z",
    ".zip",
    ".rar",
    ".tar",
    ".tar.gz",
    ".tgz",
    ".tar.xz",
    ".txz",
    ".tar.zst",
    ".tzst",
    ".tar.bz2",
    ".tbz2",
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

TAR_SUFFIXES = (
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

PDF_TOOLS = (
    "pdfunite",
    "pdfseparate",
    "pdftoppm",
    "pdftotext",
    "pdfimages",
    "pdftocairo",
    "gs",
)

IMAGE_CONVERSIONS = [
    ("JPG", "jpg", "Convert to JPG"),
    ("PNG", "png", "Convert to PNG"),
    ("WebP", "webp", "Convert to WebP"),
    ("AVIF", "avif", "Convert to AVIF"),
    ("HEIC", "heic", "Convert to HEIC"),
    ("JXL", "jxl", "Convert to JXL"),
    ("TIFF", "tiff", "Convert to TIFF"),
    ("GIF", "gif", "Convert to GIF"),
    ("PDF", "pdf", "Convert to PDF"),
    ("ISO", "iso", "Convert ISO to image"),
    ("ISO-img", "iso", "Convert image to ISO"),
]

IMAGE_FITS = [
    ("1920x1080", "Fit within 1920×1080"),
    ("1080x1080", "Fit within 1080×1080"),
    ("512x512", "Fit within 512×512"),
]


def _has(cmd):
    return shutil.which(cmd) is not None


def _mime(file):
    try:
        return (file.get_mime_type() or "").lower()
    except (AttributeError, TypeError):
        return ""


def _name(file):
    try:
        return file.get_name() or ""
    except (AttributeError, TypeError):
        return ""


def _ext(file):
    return os.path.splitext(_name(file))[1].lower()


def _is_image(file):
    mime = _mime(file)
    if mime.startswith("image/"):
        return True
    return _ext(file) in IMAGE_EXTS


def _is_pdf(file):
    return _mime(file) == "application/pdf" or _ext(file) == ".pdf"


def _is_archive(file):
    mime = _mime(file)
    if mime in (
        "application/zip",
        "application/x-7z-compressed",
        "application/x-rar",
        "application/x-rar-compressed",
        "application/gzip",
        "application/x-gzip",
        "application/x-xz",
        "application/zstd",
        "application/x-zstd",
        "application/x-tar",
        "application/x-bzip2",
        "application/x-compressed-tar",
    ):
        return True
    name = _name(file).lower()
    return any(name.endswith(ext) for ext in ARCHIVE_EXTS)


def _can_extract(file):
    name = _name(file).lower()
    if name.endswith(TAR_SUFFIXES):
        if _has("bsdtar"):
            return True
        if not _has("tar"):
            return False
        if name.endswith((".tar.zst", ".tzst")):
            return _has("zstd")
        if name.endswith((".tar.gz", ".tgz")):
            return _has("gzip")
        if name.endswith((".tar.xz", ".txz")):
            return _has("xz")
        if name.endswith((".tar.bz2", ".tbz2")):
            return _has("bzip2")
        return True
    if name.endswith(".zip"):
        return _has("7z") or _has("bsdtar") or _has("unzip")
    if name.endswith(".rar"):
        return _has("7z") or _has("bsdtar") or _has("unrar")
    return _has("7z") or _has("bsdtar")


def _is_dir(file):
    name = _name(file)
    if not name:
        return False
    try:
        mime = _mime(file)
    except (AttributeError, TypeError):
        mime = ""
    if mime == "inode/directory":
        return True
    try:
        path = file.get_location().get_path()
    except (AttributeError, TypeError):
        path = None
    return bool(path and os.path.isdir(path))


def _paths(files):
    paths = []
    for file in files:
        try:
            path = file.get_location().get_path()
        except (AttributeError, TypeError):
            path = None
        if path:
            paths.append(path)
    return paths


class FileToolsExtension(GObject.GObject, Nautilus.MenuProvider):

    def get_file_items(self, files):
        images = [f for f in files if _is_image(f)]
        pdfs = [f for f in files if _is_pdf(f)]
        archives = [f for f in files if _is_archive(f)]
        dirs = [f for f in files if _is_dir(f)]

        items = []

        if images and (_has("magick") or _has("convert")):
            item = self._image_menu(images)
            if item is not None:
                items.append(item)

        if pdfs and any(_has(tool) for tool in PDF_TOOLS):
            item = self._pdf_menu(pdfs)
            if item is not None:
                items.append(item)

        if (archives or dirs) and any(
            _has(tool)
            for tool in ("7z", "tar", "zip", "bsdtar", "unzip", "unrar")
        ):
            item = self._archive_menu(files, archives)
            if item is not None:
                items.append(item)

        return tuple(items)

    def _group(self, parent, name, label, tip):
        item = Nautilus.MenuItem(name=name, label=label, tip=tip)
        menu = Nautilus.Menu()
        item.set_submenu(menu)
        parent.append_item(item)
        return menu

    def _append(self, menu, name, label, tip, files, mode):
        if not files:
            return False
        item = Nautilus.MenuItem(name=name, label=label, tip=tip)
        item.connect("activate", self._launch, list(files), mode)
        menu.append_item(item)
        return True

    def _image_menu(self, images):
        main = Nautilus.MenuItem(
            name="FileTools::Image",
            label="Image Tools",
            tip="Convert, resize, rotate, and optimize images",
        )
        menu = Nautilus.Menu()
        main.set_submenu(menu)

        convert = self._group(
            menu,
            "FileTools::Image::Convert",
            "Convert",
            "Convert images to another format",
        )
        for tag, fmt, label in IMAGE_CONVERSIONS:
            self._append(
                convert,
                f"FileTools::Image::To{tag}",
                label,
                label,
                images,
                f"image:to:{fmt}",
            )

        resize = self._group(
            menu,
            "FileTools::Image::Resize",
            "Resize",
            "Scale images by percentage or fit a preset size",
        )
        for pct in (25, 50, 75):
            self._append(
                resize,
                f"FileTools::Image::Resize{pct}",
                f"Scale to {pct}%",
                f"Resize to {pct} percent",
                images,
                f"image:resize:{pct}",
            )
        for size, label in IMAGE_FITS:
            self._append(
                resize,
                f"FileTools::Image::Fit{size}",
                label,
                label,
                images,
                f"image:fit:{size}",
            )

        transform = self._group(
            menu,
            "FileTools::Image::Transform",
            "Rotate & Flip",
            "Rotate or mirror images",
        )
        for deg in (90, 180, 270):
            self._append(
                transform,
                f"FileTools::Image::Rotate{deg}",
                f"Rotate {deg}°",
                f"Rotate {deg} degrees",
                images,
                f"image:rotate:{deg}",
            )
        for direction, tag, label in [
            ("h", "FlipH", "Flip Horizontal"),
            ("v", "FlipV", "Flip Vertical"),
        ]:
            self._append(
                transform,
                f"FileTools::Image::{tag}",
                label,
                label,
                images,
                f"image:flip:{direction}",
            )

        iso_to_image = self._group(
            menu,
            "FileTools::Image::ISOToImage",
            "ISO to Image",
            "Extract images from an ISO file",
        )
        self._append(
            iso_to_image,
            "FileTools::Image::ISOToImage",
            "Extract ISO to Image",
            "Extract and convert images from ISO",
            images,
            "image:iso-to-image",
        )

        iso_from_image = self._group(
            menu,
            "FileTools::Image::ISOFromImage",
            "Image to ISO",
            "Create ISO from images",
        )
        self._append(
            iso_from_image,
            "FileTools::Image::ISOFromImage",
            "Create ISO from Images",
            "Create an ISO image from selected files",
            images,
            "image:image-to-iso",
        )

        strip = [f for f in images]
        pngs = [f for f in images if _ext(f) == ".png"]
        webps = [f for f in images if _ext(f) == ".webp"]
        jpegs = [f for f in images if _ext(f) in (".jpg", ".jpeg")]

        optimize = self._group(
            menu,
            "FileTools::Image::Optimize",
            "Optimize",
            "Reduce size or remove metadata",
        )
        self._append(
            optimize,
            "FileTools::Image::Strip",
            "Strip Metadata",
            "Remove EXIF and other metadata (applies orientation first)",
            strip,
            "image:strip",
        )
        self._append(
            optimize,
            "FileTools::Image::OptimizePng",
            "Optimize PNG",
            "Recompress PNG at maximum compression",
            pngs,
            "image:optimize:png",
        )
        self._append(
            optimize,
            "FileTools::Image::OptimizeWebp",
            "Optimize WebP",
            "Recompress WebP with a smaller quality target",
            webps,
            "image:optimize:webp",
        )
        for size in (500, 1000):
            self._append(
                optimize,
                f"FileTools::Image::Reduce{size}",
                f"Reduce JPEG to {size} KB",
                f"Re-encode JPEG to roughly {size} KB",
                jpegs,
                f"image:reduce:{size}",
            )

        if len(images) >= 2:
            combine = self._group(
                menu,
                "FileTools::Image::Combine",
                "Combine",
                "Combine selected images into one document",
            )
            self._append(
                combine,
                "FileTools::Image::CombinePdf",
                "Combine into PDF",
                "Combine images (sorted by name) into a PDF",
                images,
                "image:combine:pdf",
            )
            self._append(
                combine,
                "FileTools::Image::CombineGif",
                "Combine into Animated GIF",
                "Combine images (sorted by name) into an animated GIF",
                images,
                "image:combine:gif",
            )

        return main

    def _pdf_menu(self, pdfs):
        main = Nautilus.MenuItem(
            name="FileTools::Pdf",
            label="PDF Tools",
            tip="Combine, split, convert, and optimize PDF documents",
        )
        menu = Nautilus.Menu()
        main.set_submenu(menu)
        action_count = 0

        organize_actions = []
        if len(pdfs) >= 2 and _has("pdfunite"):
            organize_actions.append(
                (
                    "Combine",
                    "Combine PDFs",
                    "Combine selected PDFs (sorted by name) into one document",
                    "pdf:combine",
                )
            )
        if _has("pdfseparate"):
            organize_actions.append(
                (
                    "Split",
                    "Split into Single Pages",
                    "Write each page as its own PDF into a new folder",
                    "pdf:split",
                )
            )
        if organize_actions:
            organize = self._group(
                menu,
                "FileTools::Pdf::Organize",
                "Organize",
                "Combine or split PDF pages",
            )
            for tag, label, tip, mode in organize_actions:
                self._append(
                    organize,
                    f"FileTools::Pdf::{tag}",
                    label,
                    tip,
                    pdfs,
                    mode,
                )
            action_count += len(organize_actions)

        convert_actions = []
        if _has("pdftoppm"):
            convert_actions += [
                (
                    "Png",
                    "Export Pages to PNG",
                    "Export each page as PNG (150 dpi)",
                    "pdf:to_png",
                ),
                (
                    "Jpg",
                    "Export Pages to JPG",
                    "Export each page as JPEG (150 dpi)",
                    "pdf:to_jpg",
                ),
            ]
        if _has("pdftotext"):
            convert_actions.append(
                (
                    "Text",
                    "Extract Text",
                    "Extract text with the original page layout",
                    "pdf:text",
                )
            )
        if _has("pdfimages"):
            convert_actions.append(
                (
                    "Images",
                    "Extract Embedded Images",
                    "Extract images stored inside the PDF",
                    "pdf:images",
                )
            )
        if convert_actions:
            convert = self._group(
                menu,
                "FileTools::Pdf::Convert",
                "Convert",
                "Export pages, text, or embedded images",
            )
            for tag, label, tip, mode in convert_actions:
                self._append(
                    convert,
                    f"FileTools::Pdf::{tag}",
                    label,
                    tip,
                    pdfs,
                    mode,
                )
            action_count += len(convert_actions)

        optimize_actions = []
        if _has("gs"):
            optimize_actions += [
                (
                    "CompressEbook",
                    "Reduce to 150 DPI (Ebook)",
                    "Re-encode pages for screen reading",
                    "pdf:compress:150",
                ),
                (
                    "CompressPrint",
                    "Reduce to 300 DPI (Print)",
                    "Re-encode pages for printing",
                    "pdf:compress:300",
                ),
                ("Rotate90", "Rotate 90°", "Rotate every page 90° clockwise", "pdf:rotate:90"),
                ("Rotate180", "Rotate 180°", "Rotate every page 180°", "pdf:rotate:180"),
                ("Rotate270", "Rotate 270°", "Rotate every page 270° clockwise", "pdf:rotate:270"),
            ]
        if _has("pdftocairo"):
            optimize_actions += [
                ("PageA4", "Fit to A4", "Scale pages to fit A4", "pdf:page:a4"),
                (
                    "PageLetter",
                    "Fit to Letter",
                    "Scale pages to fit US Letter",
                    "pdf:page:letter",
                ),
            ]
        if optimize_actions:
            optimize = self._group(
                menu,
                "FileTools::Pdf::Optimize",
                "Optimize & Transform",
                "Reduce size, rotate, or change the page size",
            )
            for tag, label, tip, mode in optimize_actions:
                self._append(
                    optimize,
                    f"FileTools::Pdf::{tag}",
                    label,
                    tip,
                    pdfs,
                    mode,
                )
            action_count += len(optimize_actions)

        return main if action_count else None

    def _archive_menu(self, all_items, archives):
        main = Nautilus.MenuItem(
            name="FileTools::Archive",
            label="Archive Tools",
            tip="Compress files and folders or extract archives",
        )
        menu = Nautilus.Menu()
        main.set_submenu(menu)

        compress_actions = []
        if _has("7z"):
            compress_actions += [
                ("7z", "Compress to 7z", "archive:compress:7z"),
                ("7zPw", "Compress to 7z (password)", "archive:compress:7z:pw"),
            ]
        if _has("7z") or _has("zip"):
            compress_actions += [
                ("zip", "Compress to ZIP", "archive:compress:zip"),
                ("zipPw", "Compress to ZIP (password)", "archive:compress:zip:pw"),
            ]
        if _has("tar") and _has("gzip"):
            compress_actions.append(
                ("TarGz", "Compress to tar.gz", "archive:compress:tar.gz")
            )
        if _has("tar") and _has("xz"):
            compress_actions.append(
                ("TarXz", "Compress to tar.xz", "archive:compress:tar.xz")
            )
        if _has("tar") and _has("zstd"):
            compress_actions.append(
                ("TarZst", "Compress to tar.zst", "archive:compress:tar.zst")
            )
        if compress_actions:
            compress_menu = self._group(
                menu,
                "FileTools::Archive::Compress",
                "Compress",
                "Create one archive for each selected item",
            )
            for tag, label, mode in compress_actions:
                self._append(
                    compress_menu,
                    f"FileTools::Archive::{tag}",
                    label,
                    label,
                    all_items,
                    mode,
                )

        extract_available = any(_can_extract(f) for f in archives)
        if extract_available:
            extract_menu = self._group(
                menu,
                "FileTools::Archive::Extract",
                "Extract",
                "Extract archives into a new folder",
            )
            self._append(
                extract_menu,
                "FileTools::Archive::ExtractHere",
                "Extract to New Folder",
                "Extract each archive into a folder named after it",
                archives,
                "archive:extract",
            )

        if not compress_actions and not extract_available:
            return None
        return main

    def _launch(self, menu, files, mode):
        paths = _paths(files)
        if mode.startswith("archive:"):
            paths = [p for p in paths if os.path.isfile(p) or os.path.isdir(p)]
        else:
            paths = [p for p in paths if os.path.isfile(p)]
        if not paths:
            return
        subprocess.Popen(
            [sys.executable, HELPER, "--mode", mode, "--", *paths],
            start_new_session=True,
        )
