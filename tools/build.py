#!/usr/bin/env python3
"""Build the OGPlay compatibility page from data/apps.toml (Python 3.11+).

  python3 tools/build.py                       write site/compat/index.html
  python3 tools/build.py --check               fail if the committed page is out of date
  python3 tools/build.py import-icons <dir>    copy icons from an OGPlay library folder
                                               (<dir>/<instance>/app/icon.png; needs Pillow)
                                               (package/version_code from instance.toml;
                                                highest version_code per package wins)
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "apps.toml"
TEMPLATE = ROOT / "templates" / "compat.html"
OUTPUT = ROOT / "site" / "compat" / "index.html"
ICONS = ROOT / "site" / "compat" / "icons"
ICON_SIZE = 96  # stored size; the page shows icons at 48 CSS px

KINDS = ("game", "app")

# key -> (kind, en, zh)
CATEGORIES = {
    "action": ("game", "Action", "动作"),
    "adventure": ("game", "Adventure", "冒险"),
    "casual": ("game", "Casual", "休闲"),
    "puzzle": ("game", "Puzzle", "益智"),
    "racing": ("game", "Racing", "赛车"),
    "rpg": ("game", "RPG", "角色扮演"),
    "shooter": ("game", "Shooter", "射击"),
    "simulation": ("game", "Simulation", "模拟"),
    "sports": ("game", "Sports", "体育"),
    "strategy": ("game", "Strategy", "策略"),
    "education": ("app", "Education", "教育"),
    "media": ("app", "Media", "影音"),
    "productivity": ("app", "Productivity", "效率"),
    "reading": ("app", "Reading", "阅读"),
    "tools": ("app", "Tools", "工具"),
}

STORES = {
    "google-play": ("Google Play", "Google Play"),
    "amazon": ("Amazon Appstore", "亚马逊应用商店"),
    "samsung": ("Samsung Apps", "三星应用商店"),
}

PLATFORMS = {"macos": "macOS", "windows": "Windows", "linux": "Linux", "android": "Android"}

UI = {
    "title": ("OGPlay Compatibility", "OGPlay 兼容列表"),
    "lead": (
        "This list only includes games and apps tested by the developer on OGPlay. Other titles "
        "may also work even if they are not listed here. Listed titles reach in-game or the main "
        "screen with working video and audio. Later levels have not been checked individually, "
        "so a full playthrough is not guaranteed. Other versions of the same title may behave "
        "differently.",
        "本列表仅收录开发者在 OGPlay 上实际测试过的游戏和应用，未列出的作品也可能正常运行。"
        "已收录的作品均能进入游戏或主界面，画面和声音正常。后续关卡未逐一检查，不代表能完整通关；"
        "同一作品的其他版本表现可能不同。",
    ),
    "all": ("All", "全部"),
    "game": ("Games", "游戏"),
    "app": ("Apps", "应用"),
    "groupBy": ("Group by", "分组"),
    "none": ("None", "不分组"),
    "company": ("Company", "公司"),
    "category": ("Category", "类型"),
    "search": ("Search name, package or company", "搜索名称、包名或公司"),
    "colName": ("Name", "名称"),
    "colVersion": ("Version", "版本"),
    "colTested": ("Tested on", "测试环境"),
    "colNotes": ("Notes", "备注"),
    "res": ("Resolution", "分辨率"),
    "empty": ("No matching entries", "没有符合条件的条目"),
    "trademark": (
        "Names, icons and trademarks belong to their respective owners. Icons are shown only to "
        "identify each title.",
        "名称、图标及商标归各自所有者，图标仅用于标识作品。",
    ),
    "report": ("Report compatibility", "提交兼容报告"),
    "updated": ("Updated", "更新于"),
}

PACKAGE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$")
RESOLUTION_RE = re.compile(r"^[1-9][0-9]{2,4}x[1-9][0-9]{2,4}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def fail(errors: list[str]) -> None:
    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    sys.exit(1)


def load() -> dict:
    with DATA.open("rb") as f:
        data = tomllib.load(f)
    errors: list[str] = []
    if not DATE_RE.match(str(data.get("updated", ""))):
        errors.append("top-level 'updated' must be a YYYY-MM-DD string")
    seen: set[str] = set()
    allowed = {"package", "name", "kind", "company", "category", "version", "tested", "store",
               "resolution", "notes"}
    for i, e in enumerate(data.get("entry", [])):
        where = f"entry #{i + 1} ({e.get('package', '?')})"
        for key in ("package", "name", "kind", "company", "category", "version"):
            if not isinstance(e.get(key), str) or not e[key].strip():
                errors.append(f"{where}: '{key}' is required")
        for key in set(e) - allowed:
            errors.append(f"{where}: unknown field '{key}'")
        package = e.get("package", "")
        if isinstance(package, str) and not PACKAGE_RE.match(package):
            errors.append(f"{where}: invalid package name")
        if package in seen:
            errors.append(f"{where}: duplicate package")
        seen.add(package)
        if e.get("kind") not in KINDS:
            errors.append(f"{where}: kind must be one of {', '.join(KINDS)}")
        category = CATEGORIES.get(e.get("category"))
        if category is None:
            errors.append(f"{where}: unknown category '{e.get('category')}'")
        elif category[0] != e.get("kind"):
            errors.append(f"{where}: category '{e['category']}' is for kind '{category[0]}'")
        tested = e.get("tested")
        if not isinstance(tested, dict) or not isinstance(tested.get("ogplay"), str):
            errors.append(f"{where}: 'tested.ogplay' is required")
        elif not tested.get("platforms") or any(p not in PLATFORMS for p in tested["platforms"]):
            errors.append(f"{where}: 'tested.platforms' must list {', '.join(PLATFORMS)}")
        if "store" in e and e["store"] not in STORES:
            errors.append(f"{where}: store must be one of {', '.join(STORES)}")
        if "resolution" in e and not RESOLUTION_RE.match(str(e["resolution"])):
            errors.append(f"{where}: resolution must look like 800x480")
        notes = e.get("notes")
        if notes is not None and (not isinstance(notes, dict) or set(notes) != {"en", "zh"}):
            errors.append(f"{where}: notes must be {{ en = \"...\", zh = \"...\" }}")
    if errors:
        fail(errors)
    data["entry"] = sorted(data.get("entry", []), key=lambda e: e["name"].casefold())
    return data


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def render_row(e: dict) -> str:
    package = e["package"]
    icon = ICONS / f"{package}.webp"
    if icon.is_file():
        icon_html = (f'<img src="icons/{esc(package)}.webp" width="48" height="48" alt="" '
                     'loading="lazy" decoding="async">')
    else:
        icon_html = f'<span class="ph">{esc(e["name"][:1].upper())}</span>'
    search = " ".join((e["name"], package, e["company"])).casefold()
    notes = []
    if "store" in e:
        notes.append(f'<span class="tag" data-t="s.{e["store"]}">{esc(STORES[e["store"]][0])}</span>')
    if "resolution" in e:
        width, height = e["resolution"].split("x")
        notes.append(f'<span class="tag"><span data-t="res">{UI["res"][0]}</span> '
                     f'{width}×{height}</span>')
    if "notes" in e:
        notes.append(f'<span data-t="n.{esc(package)}">{esc(e["notes"]["en"])}</span>')
    platforms = ", ".join(PLATFORMS[p] for p in e["tested"]["platforms"])
    return (
        f'<tr data-kind="{e["kind"]}" data-company="{esc(e["company"])}" '
        f'data-cat="{e["category"]}" data-s="{esc(search)}">'
        f'<td class="ic">{icon_html}</td>'
        f'<td class="nm"><strong>{esc(e["name"])}</strong>'
        f'<code>{esc(package).replace(".", ".<wbr>")}</code></td>'
        f'<td class="co">{esc(e["company"])}</td>'
        f'<td class="ca" data-t="c.{e["category"]}">{CATEGORIES[e["category"]][1]}</td>'
        f'<td class="ve">{esc(e["version"])}</td>'
        f'<td class="te">OGPlay {esc(e["tested"]["ogplay"])} · {platforms}</td>'
        f'<td class="no">{"".join(notes)}</td></tr>'
    )


def render(data: dict) -> str:
    entries = data["entry"]
    strings = {"en": {}, "zh": {}}
    for key, (en, zh) in UI.items():
        strings["en"][key], strings["zh"][key] = en, zh
    for key, (_, en, zh) in CATEGORIES.items():
        strings["en"][f"c.{key}"], strings["zh"][f"c.{key}"] = en, zh
    for key, (en, zh) in STORES.items():
        strings["en"][f"s.{key}"], strings["zh"][f"s.{key}"] = en, zh
    for e in entries:
        if "notes" in e:
            strings["en"][f"n.{e['package']}"] = e["notes"]["en"]
            strings["zh"][f"n.{e['package']}"] = e["notes"]["zh"]
    i18n = json.dumps(strings, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    values = {
        "rows": "\n".join(render_row(e) for e in entries),
        "i18n": i18n.replace("</", "<\\/"),
        "count.all": str(len(entries)),
        "count.game": str(sum(e["kind"] == "game" for e in entries)),
        "count.app": str(sum(e["kind"] == "app" for e in entries)),
        "updated": data["updated"],
    }
    page = TEMPLATE.read_text(encoding="utf-8")
    page = re.sub(r"\{\{t:(\w+)\}\}", lambda m: esc(UI[m.group(1)][0]), page)
    page = re.sub(r"\{\{([\w.]+)\}\}", lambda m: values[m.group(1)], page)
    return page


def import_icons(library: Path, force: bool) -> None:
    from PIL import Image

    data = load()
    sources: dict[str, tuple[int, Path]] = {}
    for instance in sorted(library.glob("*/instance.toml")):
        # Only read the needed scalars: OGPlay also writes display_name.<locale>
        # alongside display_name, which conflicts under standard TOML parsing.
        metadata = tomllib.loads("\n".join(
            line for line in instance.read_text(encoding="utf-8").splitlines()
            if re.match(r"^\s*(package|version_code)\s*=", line)
        ))
        package, version_code = metadata["package"], metadata["version_code"]
        if package not in sources or version_code > sources[package][0]:
            sources[package] = (version_code, instance.parent / "app" / "icon.png")
    ICONS.mkdir(parents=True, exist_ok=True)
    for e in data["entry"]:
        source = sources.get(e["package"], (0, None))[1]
        target = ICONS / f"{e['package']}.webp"
        if target.exists() and not force:
            print(f"keep     {e['package']}")
        elif source is None or not source.is_file():
            print(f"missing  {e['package']}")
        else:
            image = Image.open(source).convert("RGBA")
            image = image.resize((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS)
            image.save(target, "WEBP", quality=90, method=6)
            print(f"wrote    {e['package']} ({target.stat().st_size} bytes)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--check", action="store_true", help="verify the committed page is current")
    sub = parser.add_subparsers(dest="command")
    icons = sub.add_parser("import-icons", help="convert <dir>/<instance>/app/icon.png to WebP",
                           description="Read */instance.toml and import app/icon.png from the "
                           "highest version_code instance for each package (needs Pillow).")
    icons.add_argument("library", type=Path)
    icons.add_argument("--force", action="store_true", help="overwrite existing icons")
    args = parser.parse_args()

    if args.command == "import-icons":
        import_icons(args.library, args.force)
        return
    page = render(load())
    if args.check:
        if not OUTPUT.is_file() or OUTPUT.read_text(encoding="utf-8") != page:
            fail([f"{OUTPUT.relative_to(ROOT)} is out of date; run python3 tools/build.py"])
        print("up to date")
        return
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(page, encoding="utf-8", newline="\n")
    print(f"wrote {OUTPUT.relative_to(ROOT)} ({len(page.encode())} bytes)")


if __name__ == "__main__":
    main()
