import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "seoul-pixel"))
import render


class GalleryTests(unittest.TestCase):
    def test_gallery_produces_distinct_resized_previews_without_live_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            flags = ["render", "--theme", "all", "--demo", "--width", "624", "--output", tmp]
            with patch.object(sys, "argv", flags), patch.object(render, "fetch_activity") as live:
                render.main()
                live.assert_not_called()
            files = set(Path(tmp).iterdir())
            self.assertEqual(files, {Path(tmp) / f"{scene}.png" for scene in render.THEMES})
            self.assertEqual(len({path.read_bytes() for path in files}), len(files))
            for path in files:
                with render.Image.open(path) as image:
                    self.assertEqual(image.size, (624, 498))

    def test_gallery_cannot_publish_or_schedule(self):
        for extra in ([], ["--demo", "--readme", "README.md"], ["--demo", "--schedule"]):
            flags = ["render", "--theme", "all", *extra]
            with patch.object(sys, "argv", flags), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as err:
                    render.main()
                self.assertEqual(err.exception.code, 2)

    def test_failed_second_encode_keeps_all_previous_previews(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            original = output / "seochon.png"
            original.write_bytes(b"previous")
            flags = ["render", "--demo", "--theme", "all", "--output", tmp]
            with patch.object(sys, "argv", flags), patch.object(render, "render") as draw:
                draw.return_value.save.side_effect = [None, OSError("disk full")]
                with self.assertRaisesRegex(OSError, "disk full"):
                    render.main()
            self.assertEqual(original.read_bytes(), b"previous")
            self.assertEqual(list(output.iterdir()), [original])
