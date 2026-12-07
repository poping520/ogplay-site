# ogplay-site

Website for [OGPlay](https://github.com/poping520/OGPlay), published with GitHub Pages:

- Compatibility list: https://poping520.github.io/ogplay-site/compat/

## Layout

| Path | Purpose |
| --- | --- |
| `data/apps.toml` | Compatibility data — the only file edited by hand for new entries |
| `templates/compat.html` | Page template (inline CSS and JS, no external resources) |
| `tools/build.py` | Validates the data and generates `site/compat/index.html` |
| `site/` | Published as-is; generated pages are committed |
| `site/compat/icons/<package>.webp` | 96×96 app icons |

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

Preview locally with `python3 -m http.server -d site`, then open http://localhost:8000/compat/.

Pushing to `main` runs `tools/build.py --check` and deploys `site/` to GitHub Pages.

Names, icons and trademarks belong to their respective owners.
