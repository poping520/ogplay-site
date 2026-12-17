# ogplay-site

Website for [OGPlay](https://github.com/poping520/OGPlay), published with GitHub Pages:

- Compatibility list: https://poping520.github.io/ogplay-site/compat/

## Layout

| Path | Purpose |
| --- | --- |
| `data/apps.toml` | Compatibility data — the only file edited by hand for new entries |
| `templates/compat.html` | Page template in the OGPlay launcher style (inline CSS and JS, no third-party resources) |
| `tools/build.py` | Validates the data, holds the page translations and generates `site/compat/index.html` |
| `site/` | Published as-is; generated pages are committed |
| `site/compat/icons/<package>.webp` | 96×96 app icons |
| `site/compat/assets/` | OGPlay logo and the SN Pro font (OFL-1.1, see `sn-pro-OFL.txt`), copied from the launcher |

## Adding an entry

Requires Python 3.11+.

1. Add an `[[entry]]` to `data/apps.toml` and bump `updated`.
2. Import its icon from an OGPlay library (needs Pillow; existing icons are kept unless `--force`):

   The importer reads `<library>/*/instance.toml` to match packages to
   `<library>/<instance>/app/icon.png`. Instance directory names may differ from
   package names; if a package has multiple instances, the highest `version_code` wins.

   ```bash
   python3 tools/build.py import-icons ~/Library/Application\ Support/OGPlay/library
   ```

3. Regenerate the page and commit both the data and `site/`:

   ```bash
   python3 tools/build.py
   ```

The page is offered in the nine languages OGPlay supports (`LANGS` in `tools/build.py`)
and follows the browser language the way OGPlay follows the system one. A new UI string
needs a translation for every language. Entry names use `name.<lang> = "..."`:
`name.en-US` is required; other languages from `LANGS` are optional and fall back to
English. Prefer official regional titles; site-owner-approved common translations may
also be used when an official title cannot be confirmed. Omit translations identical
to English.
Entry notes use `notes.<lang> = "..."`: `notes.en-US` is required once any note is given;
other languages from `LANGS` are optional and fall back to English. All name and note
values must be non-empty strings.

The static page uses English names. With JavaScript, names follow the selected
language and sort by the displayed name, including within company/category groups.
Search matches every supplied name, the package and company in any page language.

Preview locally with `python3 -m http.server -d site`, then open http://localhost:8000/compat/.

Pushing to `main` runs `tools/build.py --check` and deploys `site/` to GitHub Pages.

Names, icons and trademarks belong to their respective owners.
