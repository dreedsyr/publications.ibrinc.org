# IBR publications feed

An automatically updated list of journal articles and book chapters from the
Institutes for Behavior Resources, for display on ibrinc.org.

Once a day, a GitHub Action asks [OpenAlex](https://openalex.org/) for every work
tagged to IBR (institution ID `I4210128658`), applies the edits in a Google
Sheet, and saves the result. The web page reads that saved list.

- Live page: https://dreedsyr.github.io/publications.ibrinc.org/
- Everything OpenAlex returned, including what was filtered out: [`catalog/catalog.csv`](catalog/catalog.csv)

## Put the list on ibrinc.org

Paste this into an Elementor **HTML** widget on any page:

```html
<div id="ibr-publications"></div>
<script async src="https://dreedsyr.github.io/publications.ibrinc.org/embed.js"></script>
```

Optional settings go on the `div`:

| Attribute | Effect |
| --- | --- |
| `data-tags="Fatigue,Sleep"` | Show only papers with one of these tags (useful on a pillar page) |
| `data-limit="10"` | Show only the newest 10 |
| `data-layout="sidebar"` | Put the topic filter in a right-hand box instead of a row of buttons |

If WP Rocket's "Delay JavaScript execution" is on, add `dreedsyr.github.io` to
its exclusion list so the list loads without waiting for a click or scroll.

## One-time setup

1. **Turn on GitHub Pages.** Settings > Pages > Source: *Deploy from a branch*,
   branch `main`, folder `/docs`.
2. **Create the control sheet.** Upload
   [`sheet/IBR-publications-control-sheet.xlsx`](sheet/IBR-publications-control-sheet.xlsx)
   to Google Drive, open it, and choose File > Save as Google Sheets. Click
   Share > General access > *Anyone with the link: Viewer*. Copy the long ID from
   the address bar (the part between `/d/` and `/edit`).
3. **Add two repository secrets.** Settings > Secrets and variables > Actions >
   New repository secret:
   - `CONTROL_SHEET_ID`: the ID from step 2
   - `OPENALEX_API_KEY`: a free key from https://openalex.org/settings/api
4. **Run it.** Actions > Update publications > Run workflow.

The feed works without either secret. Without the sheet there is no hide list;
without the key, requests share a small anonymous daily allowance and can fail.

## Day-to-day editing (the Google Sheet)

| Tab | Use it to |
| --- | --- |
| `orcids` | List IBR scientists, with the year each joined, so papers that omit the IBR affiliation still appear |
| `hide` | Remove a paper from the page |
| `overrides` | Fix a title, author list, journal, year, type, or tags on one paper |
| `manual` | Add a paper OpenAlex doesn't have |

The sheet's README tab explains each column. Edits take effect at the next
daily run, or right away via Actions > Update publications > Run workflow.

To find a paper's ID, open `catalog/catalog.csv` (GitHub shows it as a
searchable table). The `status` column says why each record is or isn't on the
page: `shown`, `hidden`, `excluded-type`, or `duplicate`.

## Rules the feed follows

- Journal articles (including review articles) and book chapters only. Change
  `include_types` in `config.json` to adjust.
- No cutoff year and no citation counts.
- Tags come from keyword matches in the title, abstract, and OpenAlex keywords.
  The keywords and their patterns are in `config.json`.
- If OpenAlex or the Google Sheet can't be reached, the run fails and the page
  keeps showing the last good list. GitHub emails the repository owner.

## If something breaks

Open the Actions tab and click the failed run; the error message is on the last
lines of the "Fetch from OpenAlex" step. The usual causes are a sheet that is
no longer shared by link, or a renamed tab or column header.

GitHub pauses scheduled runs on repositories with no activity for 60 days. The
script commits at least once a week to prevent that. If runs ever stop, the
Actions tab shows a button to re-enable them.

## Files

```
config.json                 institution ID, included types, tag keywords
scripts/build.py            fetches, filters, tags, writes the outputs
tests/test_build.py         offline check of the rules above
docs/index.html             standalone page (GitHub Pages)
docs/embed.js               the list itself; also what ibrinc.org embeds
docs/data/publications.json generated: what the page shows
catalog/catalog.csv         generated: every record and its status
sheet/                      template for the Google Sheet
.github/workflows/update.yml the daily schedule
```
