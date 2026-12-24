import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "seoul-pixel"))
from readme_card import update_readme


class ReadmeCardTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.readme = Path(directory.name) / "README.md"

    def refresh(self):
        update_readme(self.readme, "namsan", "demo", 0, None, None, None, True,
                      "contributions", self.readme.parent / "namsan.png")

    def test_failed_replace_preserves_template(self):
        from unittest.mock import patch
        self.readme.write_text("Profile")
        with patch.object(Path, "replace", side_effect=OSError("disk full")), self.assertRaises(OSError):
            self.refresh()
        self.assertEqual(self.readme.read_text(), "Profile")
        self.assertEqual(list(self.readme.parent.iterdir()), [self.readme])

    def test_padded_markers_refresh_without_duplicating_the_card(self):
        self.readme.write_bytes(
            b"Intro\r\n  <!-- seoul-postcard:jongno -->  \r\nold\r\n"
            b" <!-- /seoul-postcard -->\t\r\nEnd"
        )
        self.refresh()
        updated = self.readme.read_bytes()
        self.assertTrue(updated.startswith(b"Intro\r\n<!-- seoul-postcard:namsan -->\r\n"))
        self.assertTrue(updated.endswith(b"<!-- /seoul-postcard -->\r\nEnd"))
        self.assertNotIn(b"old", updated)
        self.assertEqual(updated.count(b"<!-- seoul-postcard:"), 1)
        self.refresh()
        self.assertEqual(self.readme.read_bytes(), updated)

    def test_four_space_code_example_is_untouched(self):
        example = "    <!-- seoul-postcard:jongno -->\n    old\n    <!-- /seoul-postcard -->\n"
        self.readme.write_text(example)
        self.refresh()
        self.assertTrue(self.readme.read_text().startswith(example + "\n<!-- seoul-postcard:namsan -->"))

    def test_utf8_bom_preserves_the_first_marker_or_example(self):
        bom = b"\xef\xbb\xbf"
        old = b"<!-- seoul-postcard:jongno -->\r\nold\r\n<!-- /seoul-postcard -->\r\n"
        example = b"```html\r\n" + old + b"```\r\n"
        for prefix in [bom, bom + example]:
            with self.subTest(prefix=prefix):
                self.readme.write_bytes(prefix + old + b"After\r\n")
                self.refresh()
                result = self.readme.read_bytes()
                self.assertTrue(result.startswith(prefix + b"<!-- seoul-postcard:namsan -->\r\n"))
                self.assertTrue(result.endswith(b"<!-- /seoul-postcard -->\r\nAfter\r\n"))
                self.refresh()
                self.assertEqual(result, self.readme.read_bytes())

    def test_preserves_examples_and_refreshes_only_the_live_block(self):
        for fence, inside in [("````", "```"), ("~~~", "```")]:
            with self.subTest(fence=fence):
                example = (f"{fence}markdown\r\n{inside}\r\n<!-- seoul-postcard:seochon -->\r\n"
                           f"sample\r\n<!-- /seoul-postcard -->\r\n{fence}  \r\n")
                live = "<!-- seoul-postcard:jongno -->\r\nold\r\n<!-- /seoul-postcard -->\r\n"
                self.readme.write_bytes((example + live + "After\r\n").encode())
                self.refresh()
                first = self.readme.read_bytes()
                self.assertTrue(first.startswith(example.encode()))
                self.assertTrue(first.endswith(b"<!-- /seoul-postcard -->\r\nAfter\r\n"))
                self.assertIn(b"<!-- seoul-postcard:namsan -->\r\n", first)
                self.assertNotIn(b"\nold\r", first)
                self.refresh()
                self.assertEqual(self.readme.read_bytes(), first)

    def test_appends_after_an_example_without_live_markers(self):
        example = "```html\n<!-- seoul-postcard:jongno -->\nexample\n<!-- /seoul-postcard -->\n```\n"
        self.readme.write_text(example)
        self.refresh()
        self.assertTrue(self.readme.read_text().startswith(example + "\n<!-- seoul-postcard:namsan -->"))

    def test_open_fence_does_not_receive_a_new_card(self):
        original = "# Notes\n\n~~~html\n<!-- seoul-postcard:jongno -->\n<!-- /seoul-postcard -->\n"
        self.readme.write_text(original)
        with self.assertRaisesRegex(ValueError, "fenced code block"):
            self.refresh()
        self.assertEqual(self.readme.read_text(), original)

class LegacyBreakTests(unittest.TestCase):
    def test_refresh_cr_only_template_twice(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'README.md'
            path.write_bytes(b'Intro\r<!-- seoul-postcard:jongno -->\rold\r<!-- /seoul-postcard -->\rEnd')
            for _ in range(2):
                update_readme(path, 'namsan', 'demo', 0, None, None, None, True,
                              'contributions', path.parent / 'namsan.png')
                data = path.read_bytes()
                self.assertNotIn(b'\n', data)
                self.assertNotIn(b'old', data)
                self.assertEqual(data.count(b'<!-- seoul-postcard:'), 1)
                self.assertTrue(data.endswith(b'-->\rEnd'))
