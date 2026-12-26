# Seoul Postcards

Hang a year of GitHub activity outside a Seochon bookshop or along the Han River. Each red-and-blue *cheongsachorong* lantern marks one day. Brighter lanterns mean more activity. A *bojagi* patchwork shows the languages in your repositories.

[Add a postcard to your profile ↓](#add-a-postcard-to-your-profile)

## Choose a neighborhood

These five postcards show the same sample year, with 323 of 365 lanterns lit. Your installed postcard uses your own GitHub activity. Select any image to open the full-size postcard.

**Seochon · The bookshop alley**

[![Seochon demo postcard with a bookshop under tiled hanok roofs, 323 lit lanterns, a language quilt, and a release stamp](examples/seochon.png)](examples/seochon.png)

| Gwanghwamun · Palace plaza | Yeouido · Han River skyline |
| --- | --- |
| [![Gwanghwamun demo postcard with King Sejong and the palace gate above the lantern calendar](examples/gwanghwamun.png)](examples/gwanghwamun.png) | [![Yeouido demo postcard with the 63 Building and Parc.1 reflected in the Han River above the lantern calendar](examples/yeouido.png)](examples/yeouido.png) |

| Jongno · Cheonggyecheon stream | Namsan · The hilltop tower |
| --- | --- |
| [![Jongno demo postcard with evening market lights along Cheonggyecheon above the lantern calendar](examples/jongno.png)](examples/jongno.png) | [![Namsan demo postcard with a cable car below N Seoul Tower above the lantern calendar](examples/namsan.png)](examples/namsan.png) |

## Add a postcard to your profile

1. Review [what the action publishes](https://github.com/WEB-0/seoul-postcards#privacy-and-support), then open your **public profile repository**. Its name must match your GitHub username. For example, `octocat` would use `octocat/octocat`. Create the repository with a README if you are setting up a profile for the first time. [GitHub's profile README guide](https://docs.github.com/en/account-and-profile/how-tos/profile-customization/managing-your-profile-readme)
2. In that repository, choose **Add file → Create new file**. Name it `.github/workflows/seoul-postcard.yml` and paste the workflow below. Use `theme: daily` for a different neighborhood each day, or pick `seochon` (the default), `gwanghwamun`, `jongno`, `yeouido`, or `namsan` to keep one scene. Commit the file to the default branch. [Copy the workflow file](examples/profile-workflow.yml)

```yaml
name: Seoul Postcard
on:
  workflow_dispatch:
  schedule:
    - cron: "17 18 * * *"

permissions:
  contents: write

concurrency:
  group: seoul-postcard-${{ github.ref }}
  cancel-in-progress: false

jobs:
  postcard:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
      - uses: WEB-0/seoul-postcards@v1.1.0
        with:
          theme: daily
```

3. Open **Actions → Seoul Postcard → Run workflow**. Select the default branch and run it once. When the job succeeds, visit `github.com/YOUR-USERNAME` to see your postcard. To switch neighborhoods later, change `theme` in the workflow and run it again.

**Daily rotation** cycles through Seochon, Gwanghwamun, Jongno, Yeouido, and Namsan. The first run after midnight in Seoul picks the next scene. Repeat runs that day keep it. Each run writes `profile/daily.png` and names the scene in the image and alt text. The contribution calendar still uses UTC. [See a live postcard](https://github.com/WEB-0).

The action uses GitHub's built-in token. It commits the image and appends it to your README with links to the featured project, PR, and release when available. Later runs refresh that same block. The example schedule runs daily at **18:17 UTC**, or **03:17 the following morning in Seoul**.

## Read the details

| On the postcard | What it shows |
| --- | --- |
| Lantern calendar | The last 365 UTC dates. Each column is a week, with Sunday at the top. Brightness follows GitHub's contribution levels. **Active days** counts dates with a lit lantern. |
| Merged PRs | If the official calendar totals zero but public merged PRs are visible, lanterns light up on their merge dates. The header then says **Merged PRs**. The four light levels represent 1, 2–3, 4–7, and 8+ merges in a day. |
| Shop sign | Your first public pinned repository. If you have no public pins, the sign features your most-starred public, non-fork project, excluding the profile repository. Click the image to visit it. |
| Repos, stars, and quilt | Repos counts your public non-fork repositories. Stars adds the stars they have received. Cloth width shows each language's share by code bytes across those repositories. With more than four languages, the top three are named and the rest form **Other**. |
| Mail and postage | **Sent to** features a merged PR you authored in someone else's public repository. **Merged PR** features one in your own repository. The card prefers an external PR, selects by update time, and prints the actual merge date. The stamp shows the most recently published of the stable releases marked latest in your public non-fork repositories. |

With no qualifying PR, the address side shows the date you joined GitHub. With no qualifying release, the stamp carries the neighborhood artwork.

## Placement and troubleshooting

- **Read the calendar without the picture.** The README image description includes the UTC window and the number of active days. A day with several public merged PRs still counts as one active day when the fallback calendar is in use.
- **Move the card** by moving the whole generated block in your profile README, including both HTML comments. Keep one pair of markers. The next refresh updates the card in its new position.
- **Workflow missing in Actions?** Check that the file is under `.github/workflows/` on the default branch and Actions is enabled in the repository.
- **Push rejected?** The job needs `contents: write`, as shown above. Repository or organization rules must allow the workflow to commit to the target branch. Open the failed run to see which rule applied.
- **Few lanterns lit?** Look at the date range and the metric above the calendar. Ten PRs merged on the same date light one lantern. The example at the top deliberately uses a busy sample year.
- **Remove the postcard** by deleting your workflow, then removing the marked block from your profile README. You can also delete its generated PNG from `profile/`.

## Preview locally

From a checkout of this project, run the following with Python 3.13. Demo mode works offline after Pillow is installed. It uses the same sample year ending December 6, 2026 as the postcards above.

```sh
python -m pip install "Pillow==12.3.0"
python seoul-pixel/render.py --demo --theme namsan --output preview
```

Open `preview/namsan.png` to see the result. With `--demo --theme daily`, the fixed sample date always produces Gwanghwamun in `preview/daily.png`. To suggest a fix or a neighborhood, [open an issue](https://github.com/WEB-0/seoul-postcards/issues).

To compare all five neighborhoods on the same sample date, generate a local gallery in one pass.

```sh
python seoul-pixel/render.py --demo --theme all --width 640 --output preview
```

This writes one PNG per neighborhood, such as `preview/yeouido.png`. Use a separate preview folder because files with those names will be replaced. The gallery works offline, accepts `--demo-date`, and cannot be combined with `--readme` or `--schedule`.

## Privacy and support

WEB-0 maintains Seoul Postcards and is responsible for the action’s handling of your data, including its privacy, security, and integrity. The action runs in your workflow. It has no separate WEB-0 server, tracking pixel, or analytics service.

- **What it reads.** The renderer uses GitHub’s API to read your login, join date, contribution calendar, public pins, repositories, language totals, star counts, releases, and merged pull requests. Counts reflect what GitHub makes visible to the workflow. The renderer uses this information to draw the postcard and choose its links. It reads your README to place the card.
- **What it publishes.** The workflow uses its built-in token to commit the PNG and README to your repository. Anyone can see and copy those files in a public repository. The card can reveal when you were active. Review your contribution visibility before enabling the workflow. Never paste a personal token into the workflow or an issue.
- **Where it runs.** The example uses a GitHub-hosted runner. GitHub hosts your repository and workflow logs and may process data in your region, the United States, and other countries where it or its providers operate. See [GitHub’s privacy statement](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement). If you use your own runner, you control where it runs and how its workspace is stored.
- **How to stop.** Disable or remove the workflow, delete the marked README block and any generated PNGs you want to remove, and commit the changes. Earlier versions may remain in Git history, forks, and other copies.

For help or privacy questions, [contact WEB-0](https://github.com/WEB-0) or [open a public issue](https://github.com/WEB-0/seoul-postcards/issues). Keep sensitive details out of public reports.

## Credits and licenses

The Seoul scenes and lantern sprite were created with OpenAI ImageGen. The idea of turning contribution history into profile art was inspired by [GitHub Profile 3D Contrib](https://github.com/yoshi389111/github-profile-3d-contrib).

- Code and documentation are released under the [MIT License](LICENSE).
- You may use the illustrations and generated postcards on your GitHub profile under the [artwork terms](ARTWORK.md).
- The bundled Galmuri11 pixel font by Lee Minseo (quiple) uses the [SIL Open Font License 1.1](seoul-pixel/assets/OFL.md). [Galmuri project](https://github.com/quiple/galmuri)

For a specific sample calendar, add `--demo --theme daily --demo-date 2026-12-19` to preview Namsan. Dates must be on or after 2019-03-01. Live runs always use the current date.

Add `--calendar-csv` to save the 365 daily counts alongside the image, for example `python seoul-pixel/render.py --demo --calendar-csv --output preview`. This replaces `preview/calendar.csv`. The first column is the UTC date. The second is `contributions`, `merged_prs` for the fallback calendar, or `demo_contributions` for sample data. The gallery shares one CSV. Omit the flag for image-only output or a schedule preview.

Pass `--width 640` to the local renderer for a smaller PNG. The aspect ratio is preserved. Omit this option for native resolution.

Run `python seoul-pixel/render.py --schedule` to see the next five scenes starting today in Seoul. Use `--schedule 14` to plan two weeks, or specify any length from 1 to 366 days. Add `--demo --demo-date 2026-12-31` for a specific start date. This command makes no GitHub requests and writes no files.
