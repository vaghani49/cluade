# Catalog Image Prep

A small open-source Python tool for preparing consistent product photographs for online stores.

Preparing a new catalogue often means resizing many images manually, preserving the product's proportions and naming the resulting files consistently. Catalog Image Prep takes a folder of photographs and produces a separate folder of upload-ready images with an audit-friendly CSV report. Processing happens locally, without an API key or uploading photos to a cloud service.

## Features

- Process batches of JPEG, PNG, WebP, TIFF and BMP photographs recursively.
- Produce exact output dimensions; preserve aspect ratio with padding or crop to fill.
- Set a solid background, flatten transparent images, and correct EXIF orientation.
- Convert to JPEG, PNG or WebP and configure JPEG/WebP quality.
- Preserve original files and relative subfolders; handle filename collisions.
- Skip existing output images unless overwrite is explicitly enabled.
- Strip EXIF metadata and record each success, skip or failure in a CSV report.

## Quick start

Requires Python 3.10+ and Pillow.

```bash
git clone https://github.com/vaghani49/cluade.git
cd cluade
python -m venv .venv
# macOS / Linux:
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install .
```

Create an `input` directory containing your product photos, then run:

```bash
catalog-image-prep input output --width 1200 --height 1500
```

The defaults are a 1200 × 1500 JPEG canvas with a white background, quality 88 and aspect-ratio-preserving padding. Choose dimensions that match your storefront. No photos are included with this repository.

### Examples

Square images for catalogue cards:

```bash
catalog-image-prep input output-square --width 1080 --height 1080 --format webp --quality 85
```

Fill a banner canvas (cropping edges may remove product details):

```bash
catalog-image-prep input output-banner --width 1600 --height 900 --mode cover
```

Use a light grey background:

```bash
catalog-image-prep input output-grey --background "#eeeeee" --format png
```

You can also run `python catalog_image_prep.py --help` after installing Pillow.

## Output

Each batch creates a `report.csv` with the source and output names, processing status, original and output dimensions, output byte size and errors. Potential spreadsheet-formula prefixes in report text are escaped with an apostrophe. The report represents the latest run and is replaced on each run. Inputs and outputs must be separate, non-nested directories.

## Development and testing

```bash
python -m unittest discover -s tests -v
```

Tests generate their own synthetic images and check fitting, transparency, metadata removal, file collision handling, error recovery, overwrite protection and configuration validation.

## Current status and limitations

This is an initial development release intended for independent developers and small catalogue teams. It has no measured external adoption or download metrics yet.

The tool does not remove existing backgrounds, identify products, retouch photographs, or perform AI inference. It may enlarge small images, so use suitable source resolution. Animated images and source images larger than 40 million pixels are rejected. The resulting canvas is opaque RGB, including PNG output. Colour-critical workflows may need additional ICC colour-management support. Review the output visually before uploading to a store.

## Contributing

Bug reports, documentation suggestions and focused pull requests are welcome. Please use non-confidential or synthetic example images when reporting problems. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

MIT — see [LICENSE](LICENSE). Pillow is a separate dependency with its own licence.

This is an independent project, not affiliated with Anthropic or any storefront provider.
