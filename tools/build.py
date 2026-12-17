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
ICON_SIZE = 96  # stored size; the page shows icons at 60 CSS px

KINDS = ("game", "app")

# Languages offered by OGPlay itself (frontend/app/ui_text.cpp), in its order. Every
# translated table below lists one string per language in this order.
LANGS = ("zh-CN", "zh-TW", "en-US", "ja-JP", "ko-KR", "ru-RU", "es-ES", "pt-BR", "fr-FR")
# Each language in its own name, so a reader finds theirs whatever the page is showing.
LANG_NAMES = ("简体中文", "繁體中文", "English", "日本語", "한국어", "Русский", "Español",
              "Português (Brasil)", "Français")
DEFAULT_LANG = "en-US"  # the static page text, and the fallback for missing names/notes
EN = LANGS.index(DEFAULT_LANG)
NBSP = " "  # French puts one before ; and :

# key -> (kind, names)
CATEGORIES = {
    "action": ("game", ("动作", "動作", "Action", "アクション", "액션", "Экшен", "Acción", "Ação",
                        "Action")),
    "adventure": ("game", ("冒险", "冒險", "Adventure", "アドベンチャー", "어드벤처", "Приключения",
                           "Aventura", "Aventura", "Aventure")),
    "casual": ("game", ("休闲", "休閒", "Casual", "カジュアル", "캐주얼", "Казуальные", "Casual",
                        "Casual", "Casual")),
    "puzzle": ("game", ("益智", "益智", "Puzzle", "パズル", "퍼즐", "Головоломки", "Puzles",
                        "Quebra-cabeça", "Réflexion")),
    "racing": ("game", ("赛车", "賽車", "Racing", "レース", "레이싱", "Гонки", "Carreras", "Corrida",
                        "Course")),
    "rpg": ("game", ("角色扮演", "角色扮演", "RPG", "RPG", "RPG", "RPG", "Rol", "RPG", "RPG")),
    "shooter": ("game", ("射击", "射擊", "Shooter", "シューティング", "슈팅", "Шутеры", "Disparos",
                         "Tiro", "Tir")),
    "simulation": ("game", ("模拟", "模擬", "Simulation", "シミュレーション", "시뮬레이션",
                            "Симуляторы", "Simulación", "Simulação", "Simulation")),
    "sports": ("game", ("体育", "體育", "Sports", "スポーツ", "스포츠", "Спорт", "Deportes",
                        "Esportes", "Sport")),
    "strategy": ("game", ("策略", "策略", "Strategy", "ストラテジー", "전략", "Стратегии",
                          "Estrategia", "Estratégia", "Stratégie")),
    "education": ("app", ("教育", "教育", "Education", "教育", "교육", "Образование", "Educación",
                          "Educação", "Éducation")),
    "media": ("app", ("影音", "影音", "Media", "メディア", "미디어", "Медиа", "Multimedia", "Mídia",
                      "Multimédia")),
    "productivity": ("app", ("效率", "生產力", "Productivity", "仕事効率化", "생산성",
                             "Продуктивность", "Productividad", "Produtividade", "Productivité")),
    "reading": ("app", ("阅读", "閱讀", "Reading", "書籍", "도서", "Чтение", "Lectura", "Leitura",
                        "Lecture")),
    "tools": ("app", ("工具", "工具", "Tools", "ツール", "도구", "Инструменты", "Herramientas",
                      "Ferramentas", "Outils")),
}

STORES = {
    "google-play": ("Google Play",) * len(LANGS),
    "amazon": ("亚马逊应用商店", "亞馬遜應用程式商店", "Amazon Appstore", "Amazon アプリストア",
               "Amazon 앱스토어", "Amazon Appstore", "Amazon Appstore", "Amazon Appstore",
               "Amazon Appstore"),
    "samsung": ("三星应用商店", "三星應用程式商店", "Samsung Apps", "Samsung Apps", "Samsung Apps",
                "Samsung Apps", "Samsung Apps", "Samsung Apps", "Samsung Apps"),
}

PLATFORMS = {"macos": "macOS", "windows": "Windows", "linux": "Linux", "android": "Android"}

UI = {
    "title": ("OGPlay 兼容列表", "OGPlay 相容性清單", "OGPlay Compatibility", "OGPlay 互換性リスト",
              "OGPlay 호환성 목록", "Совместимость OGPlay", "Compatibilidad de OGPlay",
              "Compatibilidade do OGPlay", "Compatibilité OGPlay"),
    "heading": ("兼容列表", "相容性清單", "Compatibility", "互換性リスト", "호환성 목록",
                "Совместимость", "Compatibilidad", "Compatibilidade", "Compatibilité"),
    "download": ("下载", "下載", "Download", "ダウンロード", "다운로드", "Скачать", "Descargar",
                 "Baixar", "Télécharger"),
    "lead": (
        "本列表仅收录开发者在 OGPlay 上实际测试过的游戏和应用，未列出的作品也可能正常运行。"
        "已收录的作品均能进入游戏或主界面，画面和声音正常。后续关卡未逐一检查，不代表能完整通关；"
        "同一作品的其他版本表现可能不同。",
        "本清單僅收錄開發者在 OGPlay 上實際測試過的遊戲和應用程式，未列出的作品也可能正常執行。"
        "已收錄的作品均能進入遊戲或主畫面，畫面和聲音正常。後續關卡未逐一檢查，不代表能完整破關；"
        "同一作品的其他版本表現可能不同。",
        "This list only includes games and apps tested by the developer on OGPlay. Other titles "
        "may also work even if they are not listed here. Listed titles reach in-game or the main "
        "screen with working video and audio. Later levels have not been checked individually, "
        "so a full playthrough is not guaranteed. Other versions of the same title may behave "
        "differently.",
        "このリストには、開発者が OGPlay で実際にテストしたゲームとアプリのみを掲載しています。"
        "掲載されていないタイトルも動作する場合があります。掲載タイトルはゲーム本編またはメイン画面まで"
        "進み、映像と音声が正常に動作します。以降のステージは個別に確認していないため、最後まで"
        "プレイできることは保証しません。同じタイトルでもバージョンによって動作が異なる場合があります。",
        "이 목록에는 개발자가 OGPlay에서 직접 테스트한 게임과 앱만 포함되어 있으며, 목록에 없는 "
        "타이틀도 정상적으로 실행될 수 있습니다. 목록의 타이틀은 게임 본편 또는 메인 화면까지 "
        "진입하며 영상과 소리가 정상입니다. 이후 스테이지는 하나하나 확인하지 않았으므로 끝까지 "
        "플레이할 수 있다고 보장하지는 않습니다. 같은 타이틀이라도 버전에 따라 다르게 동작할 수 "
        "있습니다.",
        "В этот список входят только игры и приложения, которые разработчик проверил в OGPlay; "
        "другие тоже могут работать. Перечисленные игры и приложения доходят до игрового процесса "
        "или главного экрана с нормальными изображением и звуком. Последующие уровни отдельно не "
        "проверялись, поэтому полное прохождение не гарантируется. Другие версии того же продукта "
        "могут работать иначе.",
        "Esta lista solo incluye juegos y aplicaciones que el desarrollador ha probado en OGPlay; "
        "otros títulos que no aparecen aquí también pueden funcionar. Los títulos incluidos llegan "
        "a la partida o a la pantalla principal con imagen y sonido correctos. Los niveles "
        "posteriores no se han revisado uno por uno, por lo que no se garantiza poder completarlos. "
        "Otras versiones del mismo título pueden comportarse de forma distinta.",
        "Esta lista inclui apenas jogos e aplicativos testados pelo desenvolvedor no OGPlay; "
        "títulos que não aparecem aqui também podem funcionar. Os títulos listados chegam à "
        "partida ou à tela principal com imagem e som funcionando. As fases seguintes não foram "
        "verificadas uma a uma, então não há garantia de que seja possível jogar até o fim. Outras "
        "versões do mesmo título podem se comportar de forma diferente.",
        f"Cette liste ne comprend que les jeux et applications testés par le développeur sur "
        f"OGPlay{NBSP}; d'autres titres peuvent aussi fonctionner sans y figurer. Les titres listés "
        f"atteignent la partie ou l'écran principal avec une image et un son corrects. Les niveaux "
        f"suivants n'ont pas été vérifiés un par un{NBSP}: il n'est donc pas garanti de pouvoir "
        f"finir le jeu. D'autres versions d'un même titre peuvent se comporter différemment.",
    ),
    "language": ("语言", "語言", "Language", "言語", "언어", "Язык", "Idioma", "Idioma", "Langue"),
    "all": ("全部", "全部", "All", "すべて", "전체", "Все", "Todos", "Todos", "Tous"),
    "game": ("游戏", "遊戲", "Games", "ゲーム", "게임", "Игры", "Juegos", "Jogos", "Jeux"),
    "app": ("应用", "應用程式", "Apps", "アプリ", "앱", "Приложения", "Aplicaciones", "Aplicativos",
            "Applications"),
    "groupBy": ("分组", "分組", "Group by", "グループ", "그룹", "Группировка", "Agrupar por",
                "Agrupar por", "Grouper par"),
    "none": ("不分组", "不分組", "None", "なし", "없음", "Нет", "Ninguno", "Nenhum", "Aucun"),
    "company": ("公司", "公司", "Company", "会社", "회사", "Компания", "Empresa", "Empresa",
                "Société"),
    "category": ("类型", "類型", "Category", "カテゴリ", "카테고리", "Категория", "Categoría",
                 "Categoria", "Catégorie"),
    "search": ("搜索名称、包名或公司", "搜尋名稱、套件名稱或公司", "Search name, package or company",
               "名前・パッケージ名・会社で検索", "이름, 패키지 또는 회사 검색",
               "Поиск по названию, пакету или компании", "Buscar por nombre, paquete o empresa",
               "Buscar por nome, pacote ou empresa",
               "Rechercher un nom, un paquet ou une société"),
    "colVersion": ("版本", "版本", "Version", "バージョン", "버전", "Версия", "Versión", "Versão",
                   "Version"),
    "colTested": ("测试环境", "測試環境", "Tested on", "テスト環境", "테스트 환경", "Проверено на",
                  "Probado en", "Testado em", "Testé sur"),
    "res": ("分辨率", "解析度", "Resolution", "解像度", "해상도", "Разрешение", "Resolución",
            "Resolução", "Résolution"),
    "empty": ("没有符合条件的条目", "沒有符合條件的項目", "No matching entries",
              "該当する項目はありません", "일치하는 항목이 없습니다", "Ничего не найдено",
              "No hay resultados", "Nenhum resultado", "Aucun résultat"),
    "trademark": (
        "名称、图标及商标归各自所有者，图标仅用于标识作品。",
        "名稱、圖示及商標歸各自所有者，圖示僅用於標識作品。",
        "Names, icons and trademarks belong to their respective owners. Icons are shown only to "
        "identify each title.",
        "名称、アイコン、商標はそれぞれの権利者に帰属します。アイコンは各タイトルを識別する目的でのみ"
        "表示しています。",
        "이름, 아이콘 및 상표는 각 소유자에게 있습니다. 아이콘은 각 타이틀을 식별하는 용도로만 "
        "표시됩니다.",
        "Названия, значки и товарные знаки принадлежат их владельцам. Значки показаны только для "
        "обозначения продуктов.",
        "Los nombres, iconos y marcas comerciales pertenecen a sus respectivos propietarios. Los "
        "iconos se muestran solo para identificar cada título.",
        "Nomes, ícones e marcas registradas pertencem aos respectivos proprietários. Os ícones são "
        "exibidos apenas para identificar cada título.",
        "Les noms, icônes et marques appartiennent à leurs propriétaires respectifs. Les icônes "
        "servent uniquement à identifier chaque titre.",
    ),
    "report": ("提交兼容报告", "回報相容性", "Report compatibility", "互換性を報告", "호환성 제보",
               "Сообщить о совместимости", "Informar de compatibilidad", "Relatar compatibilidade",
               "Signaler la compatibilité"),
    "updated": ("更新于", "更新於", "Updated", "更新日", "업데이트", "Обновлено", "Actualizado el",
                "Atualizado em", "Mis à jour le"),
}

for _table in (UI, STORES, {k: v[1] for k, v in CATEGORIES.items()}):
    for _key, _row in _table.items():
        if len(_row) != len(LANGS):
            sys.exit(f"error: '{_key}' needs {len(LANGS)} translations, one per LANGS entry")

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
        for key in ("package", "kind", "company", "category", "version"):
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
        names = e.get("name")
        if (not isinstance(names, dict) or DEFAULT_LANG not in names
                or set(names) - set(LANGS)
                or not all(isinstance(v, str) and v.strip() for v in names.values())):
            errors.append(f"{where}: name must map {DEFAULT_LANG} (required) and other "
                          f"languages from {', '.join(LANGS)} to non-empty text")
        notes = e.get("notes")
        if notes is not None and (
                not isinstance(notes, dict) or DEFAULT_LANG not in notes or set(notes) - set(LANGS)
                or not all(isinstance(v, str) and v.strip() for v in notes.values())):
            errors.append(f"{where}: notes must map {DEFAULT_LANG} (required) and other "
                          f"languages from {', '.join(LANGS)} to text")
    if errors:
        fail(errors)
    data["entry"] = sorted(data.get("entry", []), key=lambda e: e["name"][DEFAULT_LANG].casefold())
    return data


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def render_row(e: dict) -> str:
    package = e["package"]
    name = e["name"][DEFAULT_LANG]
    icon = ICONS / f"{package}.webp"
    if icon.is_file():
        icon_html = (f'<img src="icons/{esc(package)}.webp" width="60" height="60" alt="" '
                     'loading="lazy" decoding="async">')
    else:
        icon_html = esc(name[:1].upper())
    search = " ".join((*e["name"].values(), package, e["company"])).casefold()
    notes = []
    if "store" in e:
        notes.append(f'<span class="tag" data-t="s.{e["store"]}">{esc(STORES[e["store"]][EN])}</span>')
    if "resolution" in e:
        width, height = e["resolution"].split("x")
        notes.append(f'<span class="tag"><span data-t="res">{UI["res"][EN]}</span> '
                     f'{width}×{height}</span>')
    if "notes" in e:
        notes.append(f'<span class="tag" data-t="n.{esc(package)}">'
                     f'{esc(e["notes"][DEFAULT_LANG])}</span>')
    notes_html = f'<div class="no">{"".join(notes)}</div>' if notes else ""
    platforms = ", ".join(PLATFORMS[p] for p in e["tested"]["platforms"])
    return (
        f'<li class="card" data-kind="{e["kind"]}" data-company="{esc(e["company"])}" '
        f'data-cat="{e["category"]}" data-s="{esc(search)}">'
        f'<div class="ic">{icon_html}</div>'
        f'<div><strong class="nm" data-t="m.{esc(package)}">{esc(name)}</strong>'
        f'<div class="by">{esc(e["company"])}<i>·</i>'
        f'<span data-t="c.{e["category"]}">{CATEGORIES[e["category"]][1][EN]}</span></div>'
        f'<code>{esc(package).replace(".", ".<wbr>")}</code>{notes_html}</div>'
        f'<div class="ft"><span class="ve"><span class="sr" data-t="colVersion">'
        f'{UI["colVersion"][EN]}</span> {esc(e["version"])}</span>'
        f'<span class="te"><span class="sr" data-t="colTested">{UI["colTested"][EN]}</span>'
        f'OGPlay {esc(e["tested"]["ogplay"])} · {platforms}</span></div></li>'
    )


def render(data: dict) -> str:
    entries = data["entry"]
    # Missing name/note translations are left out; the page falls back to DEFAULT_LANG.
    strings: dict[str, dict[str, str]] = {lang: {} for lang in LANGS}
    for i, lang in enumerate(LANGS):
        strings[lang].update({key: row[i] for key, row in UI.items()})
        strings[lang].update({f"c.{key}": names[i] for key, (_, names) in CATEGORIES.items()})
        strings[lang].update({f"s.{key}": row[i] for key, row in STORES.items()})
        for e in entries:
            if lang in e["name"]:
                strings[lang][f"m.{e['package']}"] = e["name"][lang]
            if lang in e.get("notes", {}):
                strings[lang][f"n.{e['package']}"] = e["notes"][lang]
    languages = "".join(f'<option value="{lang}" lang="{lang}">{esc(name)}</option>'
                        for lang, name in zip(LANGS, LANG_NAMES))
    i18n = json.dumps(strings, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    values = {
        "rows": "\n".join(render_row(e) for e in entries),
        "i18n": i18n.replace("</", "<\\/"),
        "languages": languages,
        "lang.default": DEFAULT_LANG,
        "count.all": str(len(entries)),
        "count.game": str(sum(e["kind"] == "game" for e in entries)),
        "count.app": str(sum(e["kind"] == "app" for e in entries)),
        "updated": data["updated"],
    }
    page = TEMPLATE.read_text(encoding="utf-8")
    page = re.sub(r"\{\{t:(\w+)\}\}", lambda m: esc(UI[m.group(1)][EN]), page)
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
