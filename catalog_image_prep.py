"""Prepare product photography locally without altering originals."""
from __future__ import annotations

import argparse
import csv
import os
import re
import sys
import tempfile
import warnings
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageColor, ImageOps

SUPPORTED = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp"}
FORMATS = {"jpeg": (".jpg", "JPEG"), "png": (".png", "PNG"), "webp": (".webp", "WEBP")}
FIELDS = ("source", "output", "status", "original_width", "original_height",
          "output_width", "output_height", "bytes", "message")


@dataclass(frozen=True)
class Settings:
    width: int = 1200
    height: int = 1500
    mode: str = "contain"
    format: str = "jpeg"
    quality: int = 88
    background: str = "#ffffff"
    overwrite: bool = False

    def validate(self) -> None:
        if not (1 <= self.width <= 10000 and 1 <= self.height <= 10000):
            raise ValueError("Dimensions must be between 1 and 10000 pixels.")
        if self.width * self.height > 40_000_000:
            raise ValueError("Canvas cannot exceed 40 million pixels.")
        if self.mode not in ("contain", "cover") or self.format not in FORMATS:
            raise ValueError("Unsupported fit mode or format.")
        if not 1 <= self.quality <= 100:
            raise ValueError("Quality must be between 1 and 100.")
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", self.background):
            raise ValueError("Background must be a hexadecimal RGB colour, e.g. #ffffff.")


def prepare_image(source: Path, settings: Settings) -> tuple[Image.Image, tuple[int, int]]:
    """Fit an EXIF-corrected still image to an opaque RGB canvas."""
    settings.validate()
    size = (settings.width, settings.height)
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(source) as opened:
            if getattr(opened, "is_animated", False):
                raise ValueError("Animated images are not supported.")
            if opened.width * opened.height > 40_000_000:
                raise ValueError("Source exceeds 40 million pixels.")
            corrected = ImageOps.exif_transpose(opened)
            original_size = corrected.size
            rgba = corrected.convert("RGBA")

    if settings.mode == "cover":
        fitted = ImageOps.fit(rgba, size, method=Image.Resampling.LANCZOS)
    else:
        fitted = ImageOps.contain(rgba, size, method=Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", size, ImageColor.getrgb(settings.background))
    position = ((size[0] - fitted.width) // 2, (size[1] - fitted.height) // 2)
    canvas.paste(fitted, position, fitted.getchannel("A"))
    return canvas, original_size


def save_image(image: Image.Image, destination: Path, settings: Settings) -> None:
    """Write atomically; avoid overwriting an existing file unless requested."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and not settings.overwrite:
        raise FileExistsError(str(destination))
    _, output_format = FORMATS[settings.format]
    options = {"quality": settings.quality} if settings.format != "png" else {}
    if settings.format == "jpeg":
        options["optimize"] = True
    fd, filename = tempfile.mkstemp(prefix=".catalog-", dir=destination.parent)
    os.close(fd)
    temporary = Path(filename)
    try:
        image.save(temporary, format=output_format, **options)
        if settings.overwrite:
            os.replace(temporary, destination)
        else:
            # Publish without clobbering a file created after the initial check.
            os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def safe_csv_value(value: str | int) -> str | int:
    """Neutralise spreadsheet formula prefixes from user-controlled filenames."""
    if isinstance(value, str) and value and (value.lstrip().startswith(("=", "+", "-", "@")) or value[0] in "\t\r\n"):
        return "'" + value
    return value


def batch(input_dir: Path, output_dir: Path, settings: Settings) -> list[dict]:
    """Process supported files recursively; report skips and errors per source."""
    settings.validate()
    root = input_dir.resolve()
    target = output_dir.resolve()
    if not root.is_dir():
        raise ValueError("Input must be an existing directory.")
    if root == target or root in target.parents or target in root.parents:
        raise ValueError("Input and output must be separate, non-nested directories.")
    sources = sorted(
        p for p in root.rglob("*")
        if p.is_file() and not p.is_symlink() and p.suffix.lower() in SUPPORTED
    )
    target.mkdir(parents=True, exist_ok=True)
    extension, _ = FORMATS[settings.format]
    rows = []
    reserved = set()
    for source in sources:
        relative = source.relative_to(root)
        destination = target / relative.with_suffix(extension)
        # Deterministic collision handling, including case-insensitive filesystems.
        key = str(destination.relative_to(target)).casefold()
        if key in reserved:
            destination = destination.with_name(f"{relative.stem}-{relative.suffix[1:].lower()}{extension}")
            counter = 2
            while str(destination.relative_to(target)).casefold() in reserved:
                destination = destination.with_name(f"{relative.stem}-{relative.suffix[1:].lower()}-{counter}{extension}")
                counter += 1
        reserved.add(str(destination.relative_to(target)).casefold())
        row = dict.fromkeys(FIELDS, "")
        row.update(source=relative.as_posix(), output=destination.relative_to(target).as_posix())
        try:
            # Avoid writing through a symlink outside the output directory.
            if not destination.resolve().is_relative_to(target):
                raise ValueError("Output path escapes the output directory.")
            if destination.exists() and not settings.overwrite:
                row.update(status="skipped", message="Output already exists.")
            else:
                image, original = prepare_image(source, settings)
                try:
                    save_image(image, destination, settings)
                    row.update(status="ok", original_width=original[0], original_height=original[1],
                               output_width=settings.width, output_height=settings.height,
                               bytes=destination.stat().st_size)
                finally:
                    image.close()
        except FileExistsError:
            row.update(status="skipped", message="Output already exists.")
        except (OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
            row.update(status="error", message=str(exc))
        rows.append(row)
    report = target / "report.csv"
    if report.is_symlink():
        raise ValueError("Refusing to write a report through a symbolic link.")
    with report.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows({key: safe_csv_value(value) for key, value in row.items()} for row in rows)
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Directory of original photos")
    parser.add_argument("output", type=Path, help="Separate output directory")
    parser.add_argument("--width", type=int, default=1200)
    parser.add_argument("--height", type=int, default=1500)
    parser.add_argument("--mode", choices=["contain", "cover"], default="contain")
    parser.add_argument("--format", choices=FORMATS, default="jpeg")
    parser.add_argument("--quality", type=int, default=88)
    parser.add_argument("--background", default="#ffffff")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args(argv)
    settings = Settings(args.width, args.height, args.mode, args.format,
                        args.quality, args.background, args.overwrite)
    try:
        rows = batch(args.input, args.output, settings)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"Error: {exc}\n")
    counts = {status: sum(row["status"] == status for row in rows)
              for status in ("ok", "skipped", "error")}
    print(f"Processed {counts['ok']}, skipped {counts['skipped']}, errors {counts['error']}.")
    print(f"Report: {args.output / 'report.csv'}")
    return int(bool(counts["error"]))


if __name__ == "__main__":
    sys.exit(main())
