import io
import json
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "seoul-pixel"))
from github_data import fetch_mail


def closed_pr(number, updated, merged=None):
    return {
        "number": number, "user": {"login": "octo"}, "html_url": f"https://github.com/octo/cards/pull/{number}",
        "base": {"repo": {"private": False}}, "updated_at": updated, "merged_at": merged,
    }


def api_page(items):
    return io.BytesIO(json.dumps(items).encode())


class HistoricalMailTests(unittest.TestCase):
    def read_mail(self, pages, repositories):
        empty_feed = {"user": {"pullRequests": {"nodes": [], "pageInfo": {"hasNextPage": False}}}}
        with patch("github_data.graphql", return_value=empty_feed), patch("github_data.urlopen", side_effect=pages) as api:
            mail, days = fetch_mail("octo", "test", date(2025, 1, 1), date(2025, 12, 31),
                                    repositories, count_days=True)
        return mail, days, api.call_count

    def test_finds_an_old_merge_beyond_a_full_page_of_unmerged_prs(self):
        first = [closed_pr(n, "2024-12-15T12:00:00Z") for n in range(2, 102)]
        second = [closed_pr(1, "2024-11-02T12:00:00Z", "2024-11-01T12:00:00Z")]
        mail, days, calls = self.read_mail([api_page(first), api_page(second)], ["octo/cards"])
        self.assertIsNotNone(mail)
        self.assertEqual(mail["number"], 1)
        self.assertFalse(days)
        self.assertEqual(calls, 2)

    def test_a_newer_known_merge_limits_history_reads_in_other_repositories(self):
        current = [closed_pr(8, "2025-03-01T13:00:00Z", "2025-03-01T11:00:00Z")]
        older = [closed_pr(n, "2024-12-15T12:00:00Z") for n in range(1, 101)]
        mail, days, calls = self.read_mail([api_page(current), api_page(older)], ["octo/cards", "octo/archive"])
        self.assertEqual(mail["number"], 8)
        self.assertEqual(days, {date(2025, 3, 1): 1})
        self.assertEqual(calls, 2)

    def test_repository_rename_does_not_double_count(self):
        stamp = "2025-03-01T00:00:00Z"
        item = dict(closed_pr(7, stamp, stamp), node_id="PR_7")
        node = {"id": "PR_7", "number": 7, "mergedAt": stamp, "updatedAt": stamp,
                "url": "https://github.com/octo/old/pull/7",
                "repository": {"visibility": "PUBLIC", "owner": {"login": "octo"}}}
        feed = {"user": {"pullRequests": {"nodes": [node], "pageInfo": {"hasNextPage": False}}}}
        with patch("github_data.graphql", return_value=feed), patch("github_data.urlopen", return_value=api_page([item])):
            _, days = fetch_mail("octo", "test", date(2025, 1, 1), date(2025, 12, 31),
                                 ["octo/cards"], count_days=True)
        self.assertEqual(days, {date(2025, 3, 1): 1})

    def test_one_merge_across_renamed_pages_keeps_the_newest_address(self):
        def page(name, stamp, more):
            node = {"id": "PR_7", "number": 7, "mergedAt": "2025-02-01T12:00:00Z",
                    "updatedAt": stamp, "url": f"https://github.com/org/{name}/pull/7",
                    "repository": {"visibility": "PUBLIC", "owner": {"login": "org"}}}
            return {"user": {"pullRequests": {
                "nodes": [node], "pageInfo": {"hasNextPage": more, "endCursor": name}
            }}}

        pages = [page("new", "2025-04-01T00:00:00Z", True),
                 page("old", "2025-03-01T00:00:00Z", False)]
        with patch("github_data.graphql", side_effect=pages):
            mail, days = fetch_mail("octo", "test", date(2025, 1, 1), date(2025, 12, 31),
                                    [], count_days=True)
        self.assertEqual(days, {date(2025, 2, 1): 1})
        self.assertEqual(mail["url"], "https://github.com/org/new/pull/7")
