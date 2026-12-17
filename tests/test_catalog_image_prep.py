import csv
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from catalog_image_prep import Settings, batch, prepare_image


class CatalogImageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "originals"
        self.source.mkdir()
        self.output = self.root / "results"

    def photo(self, name, size=(100, 50), color="red", mode="RGB"):
        path = self.source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with Image.new(mode, size, color) as image:
            image.save(path)
        return path

    def test_contain_preserves_aspect_ratio_with_padding(self):
        path = self.photo("top.png")
        with prepare_image(path, Settings(100, 100, format="png"))[0] as image:
            self.assertEqual(image.size, (100, 100))
            self.assertEqual(image.getpixel((0, 0)), (255, 255, 255))
            self.assertEqual(image.getpixel((50, 50)), (255, 0, 0))

    def test_cover_fills_canvas(self):
        path = self.photo("top.png")
        with prepare_image(path, Settings(100, 100, mode="cover"))[0] as image:
            self.assertEqual(image.getpixel((0, 0)), (255, 0, 0))

    def test_transparency_is_composited(self):
        path = self.photo("clear.png", color=(255, 0, 0, 0), mode="RGBA")
        with prepare_image(path, Settings(100, 100, background="#112233"))[0] as image:
            self.assertEqual(image.getpixel((50, 50)), (17, 34, 51))

    def test_recursive_batch_preserves_originals_and_handles_collisions(self):
        original = self.photo("tops/style.png")
        self.photo("tops/style.jpg")
        before = original.read_bytes()
        rows = batch(self.source, self.output, Settings(100, 100))
        self.assertEqual([r["status"] for r in rows], ["ok", "ok"])
        self.assertEqual(len({r["output"] for r in rows}), 2)
        self.assertEqual(original.read_bytes(), before)
        for row in rows:
            with Image.open(self.output / row["output"]) as image:
                self.assertEqual(image.size, (100, 100))
        with (self.output / "report.csv").open(newline="") as file:
            self.assertEqual(len(list(csv.DictReader(file))), 2)

    def test_reports_corrupt_input_without_stopping_batch(self):
        (self.source / "broken.jpg").write_text("Not an image")
        self.photo("good.png")
        rows = batch(self.source, self.output, Settings(20, 20))
        self.assertEqual({r["status"] for r in rows}, {"ok", "error"})

    def test_existing_outputs_are_skipped(self):
        self.photo("top.png")
        self.assertEqual(batch(self.source, self.output, Settings(20, 20))[0]["status"], "ok")
        self.assertEqual(batch(self.source, self.output, Settings(20, 20))[0]["status"], "skipped")
        self.assertEqual(batch(self.source, self.output, Settings(40, 40, overwrite=True))[0]["status"], "ok")
        with Image.open(self.output / "top.jpg") as image:
            self.assertEqual(image.size, (40, 40))

    def test_output_must_not_be_nested_in_input(self):
        with self.assertRaises(ValueError):
            batch(self.source, self.source / "resized", Settings())

    def test_exif_orientation_and_metadata_stripping(self):
        path = self.source / "rotated.jpg"
        with Image.new("RGB", (40, 20), "blue") as image:
            exif = image.getexif()
            exif[274] = 6
            image.save(path, exif=exif)
        row = batch(self.source, self.output, Settings(20, 40))[0]
        self.assertEqual((row["original_width"], row["original_height"]), (20, 40))
        with Image.open(self.output / "rotated.jpg") as image:
            self.assertFalse(image.getexif())

    def test_report_neutralises_spreadsheet_formula_filenames(self):
        self.photo("=example.png")
        batch(self.source, self.output, Settings(20, 20))
        with (self.output / "report.csv").open(newline="") as file:
            row = next(csv.DictReader(file))
        self.assertEqual(row["source"], "'=example.png")

    def test_settings_validation(self):
        for settings in (Settings(width=0), Settings(10000, 10000), Settings(quality=101), Settings(background="red")):
            with self.assertRaises(ValueError):
                settings.validate()


if __name__ == "__main__":
    unittest.main()
