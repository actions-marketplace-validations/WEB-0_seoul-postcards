import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "seoul-pixel"))
import render


class DailyThemeTests(unittest.TestCase):
    def test_demo_date_controls_calendar_and_scene(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(render, "render") as draw:
            flags = ["render", "--demo", "--demo-date", "2026-12-19", "--theme", "daily", "--output", tmp]
            draw.return_value.save.side_effect = lambda path, **kw: Path(path).touch()
            with patch.object(sys, "argv", flags):
                render.main()
            args = draw.call_args.args
            self.assertEqual(args[0], "namsan")
            self.assertEqual(max(args[1]), date(2026, 12, 19))
            self.assertEqual(args[6], max(args[1]))
            for bad in [flags[2:], ["--demo", "--demo-date", "2026-02-29"]]:
                with patch.object(sys, "argv", ["render", *bad]), self.assertRaises(SystemExit) as error:
                    render.main()
                self.assertEqual(error.exception.code, 2)

    def test_bad_template_does_not_replace_card(self):
        with tempfile.TemporaryDirectory() as tmp:
            card = Path(tmp) / "daily.png"
            card.write_bytes(b"previous card")
            readme = Path(tmp) / "README.md"
            readme.write_text("<!-- seoul-postcard:namsan -->")
            for target, error in [(readme, ValueError), (card, SystemExit)]:
                args = ["render", "--demo", "--theme", "daily", "--output", tmp, "--readme", str(target)]
                with patch.object(sys, "argv", args), self.assertRaises(error):
                    render.main()
                self.assertEqual(card.read_bytes(), b"previous card")
                self.assertEqual(readme.read_text(), "<!-- seoul-postcard:namsan -->")

    def test_schedule_crosses_year_boundary(self):
        from io import StringIO
        args = ["render", "--schedule", "--demo", "--demo-date", "2026-12-31"]
        with patch.object(sys, "argv", args), patch("sys.stdout", new_callable=StringIO) as out:
            render.main()
        rows = [row.split() for row in out.getvalue().splitlines()]
        self.assertEqual(rows[1][0], "2027-01-01")
        self.assertCountEqual([row[1] for row in rows], render.THEMES)

    def test_schedule_length_and_limits(self):
        from io import StringIO
        args = ["render", "--demo", "--demo-date", "2028-02-28", "--schedule"]
        with patch.object(sys, "argv", args + ["7"]), patch("sys.stdout", new_callable=StringIO) as out:
            render.main()
        rows = out.getvalue().splitlines()
        self.assertEqual(len(rows), 7)
        self.assertTrue(rows[1].startswith("2028-02-29 "))
        self.assertTrue(rows[-1].startswith("2028-03-05 "))
        for length in ("0", "-1", "367"):
            with patch.object(sys, "argv", args + [length]), self.assertRaises(SystemExit) as err:
                render.main()
            self.assertEqual(err.exception.code, 2)

    def test_half_size_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = ["render", "--demo", "--output", tmp, "--width", str(render.WIDTH // 2)]
            with patch.object(sys, "argv", args):
                render.main()
            with render.Image.open(Path(tmp) / "seochon.png") as image:
                self.assertEqual(image.size, (render.WIDTH // 2, 498))

    def test_failed_png_write_preserves_previous_card(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            previous = output / "daily.png"
            previous.write_bytes(b"previous card")

            def interrupted(path, **kwargs):
                Path(path).write_bytes(b"partial")
                raise OSError("disk full")

            with patch.object(sys, "argv", ["render", "--demo", "--theme", "daily", "--output", tmp]), \
                    patch.object(render, "render") as draw:
                draw.return_value.save.side_effect = interrupted
                with self.assertRaisesRegex(OSError, "disk full"):
                    render.main()
            self.assertEqual(previous.read_bytes(), b"previous card")
            self.assertEqual(list(output.iterdir()), [previous])

    def test_rotation_repeats_every_five_seoul_dates(self):
        start = date(2026, 12, 19)
        expected = ["namsan", "seochon", "gwanghwamun", "jongno", "yeouido", "namsan"]
        self.assertEqual([render.daily_theme(start + timedelta(days=i)) for i in range(6)], expected)

    def test_midnight_changes_the_scene_but_keeps_one_file_and_one_readme_block(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            readme = output / "README.md"
            args = ["render.py", "--theme", "daily", "--output", directory, "--readme", str(readme)]
            with (patch.object(sys, "argv", args),
                  patch.dict(os.environ, GITHUB_REPOSITORY_OWNER="octo", GITHUB_TOKEN="mock"),
                  patch.object(render, "datetime") as clock,
                  patch.object(render, "fetch_activity", return_value=({}, "2020-01-01", None)),
                  patch.object(render, "fetch_repositories", return_value=({"C++": 3, "R&D": 1}, {"repos": 7, "stars": 21}, None, None, [])),
                  patch.object(render, "fetch_mail", return_value=(None, {}))):
                midnight = datetime(2026, 12, 18, 15, tzinfo=timezone.utc)
                for instant, name in [(midnight - timedelta(seconds=1), "Yeouido"), (midnight, "Namsan")]:
                    clock.now.return_value = instant
                    render.main()
                    text = readme.read_text()
                    self.assertEqual(text.count("<!-- seoul-postcard:"), 1)
                    self.assertIn(f"<!-- seoul-postcard:{name.lower()} -->", text)
                    self.assertIn(f'alt="{name}, Seoul.', text)
                    self.assertIn('7 repositories, 21 stars', text)
                    self.assertIn('2025-12-19 to 2026-12-18 UTC. Active days: 0 of 365.', text)
                    self.assertIn('C++ 75%, R&amp;D 25%', text)
                    self.assertIn('src="./daily.png"', text)
                    self.assertEqual(list(output.glob("*.png")), [output / "daily.png"])

    def test_first_demo_day_has_no_history_before_joining(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(render, "render") as draw:
            args = ["render", "--demo", "--demo-date", "2019-03-01", "--output", tmp]
            draw.return_value.save.side_effect = lambda path, **kw: Path(path).touch()
            with patch.object(sys, "argv", args):
                render.main()
            _, days, _, _, release, joined, _, _, _, _, mail, _ = draw.call_args.args
            self.assertEqual(len(days), 365)
            self.assertTrue(all(days[d] == (0, 0) for d in days if d.isoformat() < joined))
            self.assertEqual(release["publishedAt"], joined)
            self.assertEqual(mail["mergedAt"], joined)

    def test_last_supported_day_renders_a_partial_week(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = ["render", "--demo", "--demo-date", date.max.isoformat(), "--output", tmp]
            with patch.object(sys, "argv", args):
                render.main()
            with render.Image.open(Path(tmp) / "seochon.png") as image:
                image.verify()

    def test_accessible_summary_follows_the_merged_calendar(self):
        with tempfile.TemporaryDirectory() as tmp:
            readme = Path(tmp) / "README.md"
            args = ["render", "--output", tmp, "--readme", str(readme)]
            counts = {date(2024, 2, 28): 4, date(2024, 2, 29): 2}
            from collections import Counter
            with (patch.object(sys, "argv", args),
                  patch.dict(os.environ, GITHUB_REPOSITORY_OWNER="octo", GITHUB_TOKEN="mock"),
                  patch.object(render, "datetime") as clock,
                  patch.object(render, "fetch_activity", return_value=({}, "2020-01-01", None)),
                  patch.object(render, "fetch_repositories", return_value=({}, {"repos": 1, "stars": 0}, None, None, [])),
                  patch.object(render, "fetch_mail", return_value=(None, Counter(counts)))):
                clock.now.return_value = datetime(2024, 2, 29, 19, tzinfo=timezone.utc)
                render.main()
            text = readme.read_text()
            self.assertIn("6 public merged PRs", text)
            self.assertIn("2023-03-02 to 2024-02-29 UTC. Active days: 2 of 365.", text)
