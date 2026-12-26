"""Render a GitHub contribution calendar below each Seoul pixel-art scene."""
import argparse
import csv
import os
import shutil
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo
from github_data import fetch_activity, fetch_repositories, fetch_mail
from postage import draw_mail, fit_text, storefront
from readme_card import read_template, update_readme
from stat_icons import glyph

from PIL import Image, ImageDraw, ImageFont, ImageOps
from textiles import fabric, motif_tile

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
PROFILE = HERE.parent / "profile"
DEMO_END = date(2026, 12, 6)  # Sample year used by the postcards in examples/.
DEMO_JOINED = date(2019, 3, 1)
WIDTH, SCENE_HEIGHT = 1248, 416
INK, PAPER, MUTED = "#17192e", "#fff0d9", "#bbc0d3"
THEMES = {
    "seochon": "#899773", "gwanghwamun": "#bf7c59", "jongno": "#508c89",
    "yeouido": "#ac8251", "namsan": "#8d6b9c",
}


def daily_theme(today):
    """Follow the rotation used on WEB-0's profile, independent of runner time zone."""
    themes = tuple(THEMES)
    return themes[today.toordinal() % len(themes)]


def sample_days(start):
    random = Random(389)
    days = {}
    for i in range(365):
        day = start + timedelta(days=i)
        if day < DEMO_JOINED:
            days[day] = 0, 0
            continue
        weights = (3, 2, 3, 3, 3) if day.weekday() >= 5 else (1, 2, 3, 5, 6)
        level = random.choices(range(5), weights=weights)[0]
        count = random.choice(((0,), (1, 2), (3, 4), (5, 6, 7), (8, 9, 10))[level])
        days[day] = count, level
    return days


@lru_cache(maxsize=1)
def lantern_sprites():
    with Image.open(ASSETS / "cheongsachorong.png") as original:
        ornament = original.convert("RGBA")
    # A shortened, slightly wider silhouette keeps the two silk panels readable at 1×.
    mini = ornament.resize((14, 25), Image.Resampling.BOX)
    lit = mini.convert("RGB")
    unlit = ImageOps.colorize(ImageOps.grayscale(lit), "#242736", "#494e64")
    sprites = []
    for intensity in (0, .23, .48, .73, 1):
        sprite = Image.blend(unlit, lit, intensity)
        # Warm up the lit core and lift its luminance at the highest levels.
        # The blue lower silk stays visible on every active day.
        if intensity >= .73:
            glow = Image.new("L", sprite.size)
            g = ImageDraw.Draw(glow)
            strength = 150 if intensity == 1 else 60
            g.ellipse((3,7,10,12), fill=strength // 2)
            g.ellipse((5,8,9,11), fill=strength)
            sprite.paste("#fff0ac", (0,0,*sprite.size), glow)
        sprite.putalpha(mini.getchannel("A"))
        sprites.append(sprite)
    return ornament, sprites


CLOTH_COLORS = ("#7396b6", "#e3aa97", "#92b3a3", "#dfc184")


def language_groups(totals):
    ranked = sorted(((name, size) for name, size in totals.items() if size > 0),
                    key=lambda item: (-item[1], item[0]))
    if len(ranked) <= 4:
        return ranked
    return ranked[:3] + [("Other", sum(size for _, size in ranked[3:]))]


def percentage(size, total):
    share = size * 100 / total
    return "<0.1%" if share < .05 else f"{share:.1f}".removesuffix(".0") + "%"


def language_panel(card, totals, small):
    draw = ImageDraw.Draw(card)
    groups = language_groups(totals)
    if not groups:
        draw.text((30,864), "No language data", font=small, fill=MUTED, anchor="lt")
        return
    total = sum(size for _, size in groups)
    x, y, width, height = 28, 805, 643, 85
    used_bytes = 0
    for rank, (name, size) in enumerate(groups):
        left = round(width * used_bytes / total)
        used_bytes += size
        right = round(width * used_bytes / total)
        color = CLOTH_COLORS[rank]
        if right > left:
            card.paste(fabric(right - left, height, color, rank), (x + left, y))
        lx, ly = x + (rank % 2) * 331, 907 + (rank // 2) * 38
        swatch = Image.new("RGB", (32, 26), color)
        swatch.paste("#fff1cf", (0,0,32,26), motif_tile(rank))
        card.paste(swatch, (lx,ly))
        draw.text((lx+43,ly+5), fit_text(draw,name,small,181), font=small, fill=PAPER, anchor="lt")
        percent = percentage(size, total)
        draw.text((lx+303,ly+5), percent, font=small, fill=PAPER, anchor="rt")


def draw_stat(card, x, key, value, small, number_font):
    draw = ImageDraw.Draw(card)
    icon = glyph(key, "#eac888")
    card.paste(icon, (x,437), icon)
    digits = f"{value:,}"
    font = number_font if draw.textlength(digits, font=number_font) <= 150 else small
    draw.text((x+33,436),digits,font=font,fill=PAPER,anchor="lt")
    draw.text((x+33,465),"Merged PRs" if key == "merged" else key.capitalize(),font=small,fill=MUTED,anchor="lt")


def calendar_totals(days):
    return sum(n for n, _ in days.values()), sum(n > 0 for n, _ in days.values())


def render(theme, days, languages, repo_stats, release, joined, end, demo, login, feature, mail, metric):
    start = end - timedelta(days=364)
    sunday = start - timedelta(days=(start.weekday() + 1) % 7)
    name = theme.capitalize()
    card = Image.new("RGB", (WIDTH, 996), INK)
    with Image.open(ASSETS / f"{theme}.png") as source:
        scene = source.convert("RGB")
    card.paste(scene, (0, 0))
    draw = ImageDraw.Draw(card)
    font = ASSETS / "Galmuri11.ttf"
    small, big = (ImageFont.truetype(str(font), size) for size in (16, 32))
    medium = ImageFont.truetype(str(font), 24)
    storefront(card,theme,feature,small,medium)
    draw.rectangle((0, SCENE_HEIGHT, WIDTH - 1, SCENE_HEIGHT + 1), fill=THEMES[theme])
    ornament, lamps = lantern_sprites()
    header_lamp = ornament.resize((28, 60), Image.Resampling.BOX)
    draw.line((41, SCENE_HEIGHT, 41, SCENE_HEIGHT + 4), fill="#b69168")
    card.paste(header_lamp, (27, SCENE_HEIGHT + 4), header_lamp)
    draw.text((72,428),name,font=big,fill=PAPER,anchor="lt")
    city_x = 85 + round(draw.textlength(name, font=big))
    draw.text((city_x,441),"· Seoul",font=small,fill=MUTED,anchor="lt")
    draw.text((72,466),f"@{login}  ·  Since {joined[:4]}",font=small,fill=MUTED,anchor="lt")
    count, active = calendar_totals(days)
    for x,key,value in [(600,"repos",repo_stats["repos"]), (807,"stars",repo_stats["stars"]),
                        (1013,metric,count)]:
        draw_stat(card,x,key,value,small,medium)

    # Each calendar column starts on Sunday.
    left, pitch = 48, 22
    first_row, row_gap = 517, 29
    # Iterate actual dates only. The final week can extend past date.max.
    for day, (_, level) in days.items():
        if start <= day <= end:
            col, row = divmod((day - sunday).days, 7)
            x = left + 8 + col * pitch
            lamp = lamps[level]
            card.paste(lamp, (x, first_row + row * row_gap), lamp)
    for row, label in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        draw.text((44, first_row + row * row_gap + 12), label, anchor="rm", font=small, fill=MUTED)

    # Skip partial starting months when the next label would collide with them.
    last_month_x = -100
    for i in range(365):
        day = start + timedelta(days=i)
        if i and day.day != 1:
            continue
        x = left + 12 + (day - sunday).days // 7 * pitch
        if not i and (day + timedelta(days=13)).month != day.month:
            continue
        if x - last_month_x >= 44:
            draw.text((x, 490), f"{day.month:02}", anchor="mt", font=small, fill=MUTED)
            last_month_x = x

    period = f"{start:%Y-%m-%d} → {end:%Y-%m-%d}     ·     {active}/365 active days"
    if demo:
        period += "     ·     DEMO"
    draw.text((26, 740), period, font=small, fill=MUTED, anchor="lt")
    draw.text((WIDTH - 182, 740), "0", font=small, fill=MUTED, anchor="rt")
    for level, lamp in enumerate(lamps):
        card.paste(lamp, (WIDTH - 170 + 22 * level, 734), lamp)
    draw.text((WIDTH - 50, 740), "+", font=small, fill=MUTED, anchor="lt")
    draw.line((26,775,WIDTH-26,775),fill="#3c3c4d")
    language_panel(card,languages,small)
    draw_mail(card,scene,theme,release,mail,joined,small,medium)
    return card


def write_calendar(path, start, days, metric, demo):
    """Use the same 365 UTC days and fallback metric as the rendered card."""
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        label = "merged_prs" if metric == "merged" else "contributions"
        writer.writerow(["date_utc", "demo_" + label if demo else label])
        for offset in range(365):
            day = start + timedelta(days=offset)
            writer.writerow([day.isoformat(), days.get(day, (0, 0))[0]])


def publish_previews(previews):
    """Restore previous outputs if replacing a later PNG or CSV fails."""
    # A staged file inherits the current umask, not the previous output's
    # permissions. Set its mode before publication, including single-card runs.
    for pending, target in previews:
        if not target.is_symlink() and target.is_file():
            pending.chmod(target.stat().st_mode & 0o777)
    if len(previews) == 1:
        pending, target = previews[0]
        pending.replace(target)
        return
    backups = {}
    # Back up in the staging directory before changing any published file.
    for pending, target in previews:
        if target.is_symlink() or target.exists():
            if not target.is_symlink() and not target.is_file():
                raise OSError(f"Expected an output file at {target}")
            backup = pending.with_suffix(".previous")
            shutil.copy2(target, backup, follow_symlinks=False)
            backups[target] = backup
    published = []
    try:
        for pending, target in previews:
            pending.replace(target)
            published.append(target)
    except OSError:
        for target in reversed(published):
            if target in backups:
                backups[target].replace(target)
            else:
                target.unlink()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="use clearly marked sample data")
    parser.add_argument("--theme", choices=(*THEMES, "daily", "all"), default="seochon",
                        help="choose a neighborhood, daily rotation, or all for offline demos")
    parser.add_argument("--output", type=Path, default=PROFILE)
    parser.add_argument("--readme", type=Path, help="refresh a marked block in this README")
    parser.add_argument("--demo-date", metavar="YYYY-MM-DD", help="last day of the sample calendar")
    parser.add_argument("--calendar-csv", action="store_true",
                        help="also save the underlying daily counts in calendar.csv")
    parser.add_argument("--width", type=int, help="output width in pixels (320 to native width)")
    parser.add_argument("--schedule", nargs="?", type=int, const=len(THEMES), metavar="DAYS",
                        help="preview 1 to 366 days without rendering (default: one rotation)")
    args = parser.parse_args()
    calendar = args.output / "calendar.csv"
    if args.calendar_csv:
        if args.schedule is not None:
            parser.error("--calendar-csv cannot be used with --schedule")
        if args.readme and args.readme.resolve() == calendar.resolve():
            parser.error("README and calendar paths must differ")
    if args.theme == "all":
        if not args.demo or args.readme or args.schedule is not None:
            parser.error("--theme all requires --demo and cannot update a README or print a schedule")
    if args.width is not None and not 320 <= args.width <= WIDTH:
        parser.error(f"--width must be between 320 and {WIDTH}")
    demo_end = DEMO_END
    if args.demo_date is not None:
        if not args.demo:
            parser.error("--demo-date requires --demo")
        try:
            demo_end = date.fromisoformat(args.demo_date)
        except ValueError:
            parser.error("use YYYY-MM-DD for --demo-date")
        if demo_end.isoformat() != args.demo_date or demo_end < DEMO_JOINED:
            parser.error("use YYYY-MM-DD on or after the sample profile creation date (2019-03-01)")
    now = datetime.now(timezone.utc)
    end = demo_end if args.demo else now.date()
    if args.schedule is not None:
        if not 1 <= args.schedule <= 366:
            parser.error("--schedule requires 1 to 366 days")
        first = demo_end if args.demo else now.astimezone(ZoneInfo("Asia/Seoul")).date()
        if first > date.max - timedelta(days=args.schedule - 1):
            parser.error("schedule exceeds the supported date range")
        for offset in range(args.schedule):
            day = first + timedelta(days=offset)
            print(day.isoformat(), daily_theme(day))
        return
    start = end - timedelta(days=364)
    metric = "contributions"
    if args.demo:
        days = sample_days(start)
        languages = {"Python": 4500, "TypeScript": 3000, "Kotlin": 1700, "CSS": 800}
        repo_stats = {"repos": 24, "stars": 135}
        login = "demo"
        feature = {"name": "lantern-atlas", "nameWithOwner":"demo/lantern-atlas"}
        release = {"name":"lantern-atlas", "tagName":"v1.4.0",
                   "publishedAt":max(DEMO_JOINED, end - timedelta(days=8)).isoformat()}
        mail = {"number":42,"external":True,"mergedAt":max(DEMO_JOINED, end - timedelta(days=3)).isoformat(),
                "repository":{"name":"pixel-garden","nameWithOwner":"demo-studio/pixel-garden"}}
        joined = DEMO_JOINED.isoformat()
    else:
        login, token = os.getenv("GITHUB_REPOSITORY_OWNER"), os.getenv("GITHUB_TOKEN")
        if not login or not token:
            parser.exit(1, "Set GITHUB_REPOSITORY_OWNER and GITHUB_TOKEN to read live data.\n")
        try:
            days, joined, pinned = fetch_activity(login, token, start, now)
            languages, repo_stats, release, popular, public_repos = fetch_repositories(login, token)
            feature = pinned or popular
            empty_calendar = not any(count for count, _ in days.values())
            mail, merged_days = fetch_mail(login, token, start, end, public_repos, count_days=empty_calendar)
            if empty_calendar and merged_days:
                metric = "merged"
                days = {}
                for offset in range(365):
                    day = start + timedelta(days=offset)
                    count = merged_days[day]
                    days[day] = count, min(4, count.bit_length())
        except (OSError, ValueError, KeyError) as error:
            parser.exit(1, f"Could not read GitHub profile data: {error}\n")
    args.output.mkdir(parents=True, exist_ok=True)
    # Keep the output path stable for publish.sh, but label the actual neighborhood.
    dest = args.output / f"{args.theme}.png"
    if args.readme:
        if args.readme.resolve() == dest.resolve():
            parser.error("README and image paths must differ")
        read_template(args.readme)
    theme = args.theme
    if theme == "daily":
        today = demo_end if args.demo else now.astimezone(ZoneInfo("Asia/Seoul")).date()
        theme = daily_theme(today)
    scenes = THEMES if args.theme == "all" else (theme,)
    # Finish encoding all scenes before replacing any of the existing previews.
    with TemporaryDirectory(dir=args.output) as staging:
        previews = []
        for scene in scenes:
            card = render(scene, days, languages, repo_stats, release, joined, end, args.demo,
                          login, feature, mail, metric)
            if args.width and args.width != WIDTH:
                height = round(card.height * args.width / card.width)
                card = card.resize((args.width, height), Image.Resampling.LANCZOS)
            target = args.output / f"{scene}.png" if args.theme == "all" else dest
            pending = Path(staging) / target.name
            card.save(pending, optimize=True)
            previews.append((pending, target))
        if args.calendar_csv:
            pending = Path(staging) / calendar.name
            write_calendar(pending, start, days, metric, args.demo)
            previews.append((pending, calendar))
        publish_previews(previews)
        for _, target in previews:
            print(target)
    if args.readme:
        count, active = calendar_totals(days)
        groups = language_groups(languages)
        total = sum(size for _, size in groups)
        shares = ", ".join(f"{name} {percentage(size, total)}" for name, size in groups)
        summary = (f"{start} to {end} UTC. Active days: {active} of 365. "
                   f"{repo_stats['repos']:,} repositories, {repo_stats['stars']:,} stars. "
                   + (shares or "No language data") + ".")
        update_readme(args.readme, theme, login, count, feature, mail, release, args.demo,
                      metric, dest, summary=summary)


if __name__ == "__main__":
    main()
