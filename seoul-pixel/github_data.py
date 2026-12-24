"""Read contribution activity, repository statistics, and language sizes from the GitHub GraphQL API."""
import json
from collections import Counter
from datetime import date, datetime, time, timezone
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

LEVELS = ("NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE")
DAYS_QUERY = """
query SeoulCalendar($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    createdAt
    pinnedItems(first: 6, types: [REPOSITORY]) {
      nodes { ... on Repository { name nameWithOwner url visibility } }
    }
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar { weeks { contributionDays { date contributionCount contributionLevel } } }
    }
  }
}
"""
LANGUAGE_FIELDS = """
  edges { size node { name } }
  pageInfo { hasNextPage endCursor }
"""
REPOS_QUERY = """
query SeoulRepositories($login: String!, $after: String) {
  user(login: $login) {
    repositories(first: 40, after: $after, ownerAffiliations: [OWNER], privacy: PUBLIC) {
      pageInfo { hasNextPage endCursor }
      nodes {
        id name nameWithOwner url stargazerCount isFork
        latestRelease { tagName publishedAt isDraft isPrerelease url }
        languages(first: 100) { %s }
      }
    }
  }
}
""" % LANGUAGE_FIELDS
MORE_LANGUAGES = """
query SeoulLanguages($id: ID!, $after: String!) {
  node(id: $id) {
    ... on Repository { languages(first: 100, after: $after) { %s } }
  }
}
""" % LANGUAGE_FIELDS


def graphql(token, query, variables):
    request = Request("https://api.github.com/graphql",
                      data=json.dumps({"query": query, "variables": variables}).encode(),
                      headers={"Authorization": f"Bearer {token}", "User-Agent": "seoul-pixel-profile",
                               "Content-Type": "application/json"})
    with urlopen(request, timeout=45) as response:
        payload = json.load(response)
    if payload.get("errors"):
        raise ValueError(" / ".join(error["message"] for error in payload["errors"]))
    return payload["data"]


def fetch_activity(login, token, start, now):
    since = datetime.combine(start, time.min, tzinfo=timezone.utc)
    variables = {"login": login, "from": since.isoformat(), "to": now.isoformat()}
    user = graphql(token, DAYS_QUERY, variables)["user"]
    if user is None:
        raise ValueError(f"GitHub user not found: {login}")
    collection = user["contributionsCollection"]
    calendar = collection["contributionCalendar"]
    days = {}
    for week in calendar["weeks"]:
        for item in week["contributionDays"]:
            day = date.fromisoformat(item["date"])
            if start <= day <= now.date():
                days[day] = item["contributionCount"], LEVELS.index(item["contributionLevel"])
    if not days:
        raise ValueError("GitHub returned no calendar dates.")
    pinned = next((item for item in user["pinnedItems"]["nodes"]
                   if item and item.get("visibility") == "PUBLIC"), None)
    return days, user["createdAt"][:10], pinned


def fetch_repositories(login, token):
    languages = Counter()
    stats = dict(repos=0, stars=0)
    public_repos = []
    newest = None
    featured = None
    cursor = None
    while True:
        data = graphql(token, REPOS_QUERY, {"login": login, "after": cursor})
        repositories = data["user"]["repositories"]
        for repo in repositories["nodes"]:
            public_repos.append(repo["nameWithOwner"])
            if repo["isFork"]:
                continue
            stats["repos"] += 1
            stats["stars"] += repo["stargazerCount"]
            if repo["name"].casefold() != login.casefold():
                rank = (-repo["stargazerCount"], repo["nameWithOwner"].casefold())
                if featured is None or rank < featured[0]:
                    featured = (rank, {key: repo[key] for key in ("name", "nameWithOwner", "url")})
            release = repo["latestRelease"]
            if release and release["publishedAt"] and not release["isDraft"] and not release["isPrerelease"]:
                if newest is None or (release["publishedAt"], repo["name"]) > (newest["publishedAt"], newest["name"]):
                    newest = {**release, "name": repo["name"], "nameWithOwner": repo["nameWithOwner"]}
            page = repo["languages"]
            while True:
                for edge in page["edges"]:
                    languages[edge["node"]["name"]] += edge["size"]
                if not page["pageInfo"]["hasNextPage"]:
                    break
                variables = {"id": repo["id"], "after": page["pageInfo"]["endCursor"]}
                page = graphql(token, MORE_LANGUAGES, variables)["node"]["languages"]
        if not repositories["pageInfo"]["hasNextPage"]:
            return languages, stats, newest, featured[1] if featured else None, public_repos
        cursor = repositories["pageInfo"]["endCursor"]


PULL_REQUESTS = """
query SeoulMail($login: String!, $after: String) {
  user(login: $login) {
    pullRequests(first: 100, after: $after, states: MERGED, orderBy: {field: UPDATED_AT, direction: DESC}) {
      nodes { id number url mergedAt updatedAt repository { name nameWithOwner visibility owner { login } } }
      pageInfo { hasNextPage endCursor }
    }
  }
}
"""


def public_repo_merges(full_name, login, start, token, latest_update=""):
    """Read public PRs at their source when the account-level feed omits them."""
    page = 1
    path = quote(full_name, safe="/")
    calendar_start = start.isoformat()
    while True:
        url = (f"https://api.github.com/repos/{path}/pulls?state=closed"
               f"&sort=updated&direction=desc&per_page=100&page={page}")
        request = Request(url, headers={"User-Agent": "seoul-pixel-profile",
                                        "Accept": "application/vnd.github+json"})
        try:
            response = urlopen(request, timeout=45)
        except HTTPError as error:
            # A hosted runner may share the anonymous hourly allowance with other jobs.
            if error.code not in (403, 429) or error.headers.get("X-RateLimit-Remaining") != "0":
                raise
            error.close()
            request.add_header("Authorization", f"Bearer {token}")
            response = urlopen(request, timeout=45)
        with response:
            items = json.load(response)
        for item in items:
            if (item["base"].get("repo") or {}).get("private", True):
                continue
            author = (item.get("user") or {}).get("login", "")
            if item.get("merged_at") and author.casefold() == login.casefold():
                latest_update = max(latest_update, item["updated_at"])
                yield {
                    "id": item.get("node_id"), "number": item["number"], "url": item["html_url"],
                    "mergedAt": item["merged_at"], "updatedAt": item["updated_at"],
                    "repository": {"name": full_name.split("/", 1)[1], "nameWithOwner": full_name},
                    "external": False,
                }
        if len(items) < 100:
            return
        # Older pages must be irrelevant to both the calendar and the featured PR.
        if latest_update and items[-1]["updated_at"] < min(calendar_start, latest_update):
            return
        page += 1


def fetch_mail(login, token, start, end, public_repos, count_days=False):
    """Combine public account and repository records, matching by URL or stable node ID."""
    records = {}
    seen_ids = set()
    cursor = None
    found_external = False
    while True:
        page = graphql(token, PULL_REQUESTS, {"login": login, "after": cursor})["user"]["pullRequests"]
        for pull in page["nodes"]:
            repo = pull.get("repository")
            if not repo or repo["visibility"] != "PUBLIC" or not pull["mergedAt"]:
                continue
            # Newest updates arrive first. A rename between pages can give
            # the same PR a second URL even within the GraphQL feed.
            if pull["url"] in records or (pull.get("id") and pull["id"] in seen_ids):
                continue
            if pull.get("id"):
                seen_ids.add(pull["id"])
            external = repo["owner"]["login"].casefold() != login.casefold()
            records[pull["url"]] = {**pull, "external": external}
            found_external = found_external or external
        oldest_update = page["nodes"][-1]["updatedAt"][:10] if page["nodes"] else None
        read_window = count_days and (oldest_update is None or oldest_update >= start.isoformat())
        if not page["pageInfo"]["hasNextPage"] or (found_external and not read_window):
            break
        cursor = page["pageInfo"]["endCursor"]

    # GitHub app tokens can get a partial or empty user feed even for public PRs.
    if count_days or not records:
        # An external PR already wins the address slot over every owned-repository PR.
        latest_update = (start.isoformat() if found_external else
                         max((pull["updatedAt"] for pull in records.values()), default=""))
        for full_name in public_repos:
            for pull in public_repo_merges(full_name, login, start, token, latest_update):
                # The URL can change between requests when a repository moves.
                if pull.get("id"):
                    if pull["id"] in seen_ids:
                        continue
                    seen_ids.add(pull["id"])
                records.setdefault(pull["url"], pull)
                latest_update = max(latest_update, pull["updatedAt"])
    dated = Counter()
    if count_days:
        for pull in records.values():
            day = date.fromisoformat(pull["mergedAt"][:10])
            if start <= day <= end:
                dated[day] += 1
    mail = max(records.values(), key=lambda pr: (pr["external"], pr["updatedAt"], pr["url"]),
               default=None)
    return mail, dated
