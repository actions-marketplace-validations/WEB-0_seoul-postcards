import contextlib
import csv
from datetime import date
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "seoul-pixel"))
import render


class GalleryTests(unittest.TestCase):
    def test_calendar_matches_demo_including_leap_day(self):
        with tempfile.TemporaryDirectory() as tmp:
            flags = ["render", "--demo", "--demo-date", "2024-02-29", "--calendar-csv", "--output", tmp]
            with patch.object(sys, "argv", flags):
                render.main()
            with (Path(tmp) / "calendar.csv").open(newline="") as stream:
                header, *rows = csv.reader(stream)
            self.assertEqual(header, ["date_utc", "demo_contributions"])
            self.assertEqual(len(rows), 365)
            self.assertEqual((rows[0][0], rows[-1][0]), ("2023-03-02", "2024-02-29"))
            days = render.sample_days(date(2023, 3, 2))
            self.assertEqual(sum(int(n) for _, n in rows), render.calendar_totals(days)[0])

    def test_calendar_names_the_fallback_metric_and_fills_missing_dates(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "calendar.csv"
            render.write_calendar(path, date(2026, 1, 1), {date(2026, 1, 2): (3, 2)}, "merged", False)
            self.assertEqual(path.read_text().splitlines()[:3],
                             ["date_utc,merged_prs", "2026-01-01,0", "2026-01-02,3"])

    def test_calendar_conflicts_do_not_overwrite_the_card(self):
        with tempfile.TemporaryDirectory() as tmp:
            flags = ["render", "--demo", "--calendar-csv", "--output", tmp]
            image = Path(tmp) / "seochon.png"
            image.write_bytes(b"original")
            csv_path = Path(tmp) / "calendar.csv"
            for more in (["--schedule"], ["--readme", str(csv_path)]):
                with patch.object(sys, "argv", flags + more), contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit):
                        render.main()
            csv_path.mkdir()
            with patch.object(sys, "argv", flags), self.assertRaises(OSError):
                render.main()
            self.assertEqual(image.read_bytes(), b"original")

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

    def test_failed_publish_restores_old_files_and_removes_new_ones(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            original = output / "seochon.png"
            original.write_bytes(b"old")
            original.chmod(0o640)
            replace = Path.replace

            def interrupt(path, target):
                if target.name == "jongno.png":
                    raise OSError("cannot replace third scene")
                return replace(path, target)

            flags = ["render", "--demo", "--theme", "all", "--output", tmp]
            with patch.object(sys, "argv", flags), patch.object(Path, "replace", interrupt), \
                    contextlib.redirect_stdout(io.StringIO()) as log:
                with self.assertRaisesRegex(OSError, "third scene"):
                    render.main()
            self.assertEqual(log.getvalue(), "")
            self.assertEqual(list(output.iterdir()), [original])
            self.assertEqual(original.read_bytes(), b"old")
            self.assertEqual(original.stat().st_mode & 0o777, 0o640)

    def test_directory_in_gallery_does_not_replace_an_earlier_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            original = output / "seochon.png"
            original.write_bytes(b"old")
            (output / "namsan.png").mkdir()
            with patch.object(sys, "argv", ["render", "--demo", "--theme", "all", "--output", tmp]):
                with self.assertRaises(OSError):
                    render.main()
            self.assertEqual(original.read_bytes(), b"old")
            self.assertEqual(len(list(output.iterdir())), 2)
