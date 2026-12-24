"""Refresh only the Seoul postcard block chosen by the profile owner."""
import html
import os
import re
import shutil
from tempfile import TemporaryDirectory
from pathlib import Path
from urllib.parse import quote

MARKUP = re.compile(
    r"^ {0,3}(?:(?P<fence>`{3,}|~{3,})(?P<info>[^\r\n]*)"
    r"|(?P<opening><!-- seoul-postcard:[a-z]+ -->)|<!-- /seoul-postcard -->)[ \t]*\r?$",
    re.MULTILINE,
)


def postcard_markers(text):
    starts, ends = [], []
    fence = ""
    # A lone CR is also a Markdown line break. Keep offsets identical
    # so the untouched parts of the original file stay byte-for-byte intact.
    for match in MARKUP.finditer(re.sub(r"\r(?!\n)", "\n", text)):
        run = match["fence"]
        if run is None:
            if not fence:
                markers = starts if match["opening"] else ends
                markers.append(match)
        elif fence:
            if run.startswith(fence) and not match["info"].strip(" \t"):
                fence = ""
        elif run.startswith("~") or "`" not in match["info"]:
            fence = run
    if fence and not starts and not ends:
        raise ValueError("Close the fenced code block before appending a Seoul postcard.")
    return starts, ends


def link(label, url):
    return f'<a href="{html.escape(url, quote=True)}">{html.escape(label)}</a>'


def read_template(path):
    path = Path(path)
    original = ""
    if path.exists():
        with path.open(encoding="utf-8", newline="") as stream:
            original = stream.read()
    # A UTF-8 signature precedes the first Markdown line, outside marker offsets.
    signature = "\ufeff" if original.startswith("\ufeff") else ""
    original = original[len(signature):]
    starts, ends = postcard_markers(original)
    if starts or ends:
        if len(starts) != 1 or len(ends) != 1 or starts[0].end() >= ends[0].start():
            raise ValueError("Expected one complete pair of Seoul postcard markers in the README.")
    return signature, original, starts, ends


def update_readme(path, theme, login, count, feature, mail, release, demo, metric, image_path, *, summary=""):
    path = Path(path)
    signature, original, starts, ends = read_template(path)
    unit = "public merged PRs" if metric == "merged" else "contributions"
    alt = (f"{theme.capitalize()}, Seoul. {login}: {count:,} {unit} in 365 days. "
           "Each lantern is a day. Woven bands show repository language shares.")
    if summary:
        alt += " " + summary
    if demo:
        alt = "DEMO. " + alt
    relative_image = quote(os.path.relpath(image_path, path.parent).replace(os.sep, "/"))
    image = f'<img src="./{relative_image}" alt="{html.escape(alt, quote=True)}">'
    links = []
    if not demo:
        if feature:
            image = f'<a href="{html.escape(feature["url"], quote=True)}">{image}</a>'
            links.append(link(feature["nameWithOwner"], feature["url"]))
        if mail:
            label = f'{mail["repository"]["nameWithOwner"]}#{mail["number"]}'
            links.append(link(label, mail["url"]))
        if release:
            links.append(link(release["name"] + " " + release["tagName"], release["url"]))
    body = [image]
    if links:
        body += ["", " · ".join(links)]
    first_break = re.search(r"\r\n|[\r\n]", original)
    newline = first_break[0] if first_break else "\n"
    card = newline.join([f"<!-- seoul-postcard:{theme} -->", "", *body, "", "<!-- /seoul-postcard -->"])
    if starts:
        if ends[0][0].endswith("\r"):
            card += "\r"
        result = original[:starts[0].start()] + card + original[ends[0].end():]
    else:
        gap = "" if not original or original.endswith(newline * 2) else newline
        if original and not original.endswith(newline):
            gap = newline * 2
        result = original + gap + card + newline
    if result != original:
        target = path.resolve()
        with TemporaryDirectory(dir=target.parent) as directory:
            pending = Path(directory) / target.name
            pending.write_bytes((signature + result).encode("utf-8"))
            if target.exists():
                shutil.copymode(target, pending)
            pending.replace(target)
