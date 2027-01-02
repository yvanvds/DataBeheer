"""De licenties van de cursus, van de eigen code en van materiaal van anderen (issue #96).

De cursus valt onder CC BY-SA 4.0 en de eigen code onder MIT; materiaal van
anderen houdt zijn eigen licentie. Drie lagen, net als in de andere tests:

- brontests: footer, LICENSE, README, CITATION.cff en package.json noemen
  dezelfde licentie (die van package.json en CITATION.cff controleert
  tests/test_repo_metadata.py mee), LICENSE-CODE bestaat, elke map met een
  bibliotheek of lettertype in book/_static heeft haar licentietekst naast zich
  en staat in de bronnenlijst (book/licentie_en_bronnen.md), en het leerplan en
  de figuren van anderen zijn weg. Het zelf getekende schema van AdventureWorks
  toont precies de tabellen, kolommen en sleutels van de databank;
- tests op de gebouwde site: de licentieteksten staan ook op de site, met die
  van de bouwsoftware (book/_ext/licenties_bouwsoftware.py);
- een e2e-test in Chromium: van de intro naar de bronnenlijst naar een
  licentietekst, en het schema dat zichtbaar in de les staat.

    teachbooks build book
    pytest tests/test_licenties.py
"""
from __future__ import annotations

import functools
import html
import http.server
import json
import re
import sqlite3
import threading
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import yaml

try:
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import expect, sync_playwright
except ImportError:  # pragma: no cover - zonder playwright wordt de e2e-test overgeslagen
    sync_playwright = None

ROOT = Path(__file__).resolve().parents[1]
BOOK = ROOT / "book"
STATIC = BOOK / "_static"
HTML = BOOK / "_build" / "html"
SOURCES = BOOK / "licentie_en_bronnen.md"
SOURCES_PAGE = "licentie_en_bronnen.html"
SCHEMA = BOOK / "figures" / "adventureworks_schema.svg"

LICENSE_NAME = "CC BY-SA 4.0"
LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
OLD_LICENSE = re.compile(r"CC[ -]BY[ -]4\.0|creativecommons\.org/licenses/by/4\.0")

#: Submappen van book/_static zonder materiaal van anderen. In db/ staat dat er
#: wel (AdventureWorks), naast de eigen databanken.
OWN_STATIC_DIRS = {"plink", "excel"}
#: Door de build gemaakt, dus niet in de repo.
GENERATED = "_static/licenties/bouwsoftware.txt"
#: Pakketten uit package-lock.json die niet in de CodeMirror-bundel zitten:
#: esbuild bouwt ze, sql.js staat apart, crelt valt bij het bundelen weg.
NOT_IN_BUNDLE = re.compile(r"^(esbuild|@esbuild/.*|sql\.js|crelt)$")

NO_BUILD = "geen build in book/_build/html (draai `teachbooks build book`)"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def words(text: str) -> str:
    return " ".join(text.split())


def source_rows() -> list[str]:
    """De tabelrijen van de bronnenlijst (zonder kop en streepjesregel)."""
    rows = [line for line in read(SOURCES).splitlines() if line.startswith("| ")]
    assert rows and rows[0] == "| Onderdeel | Rechthebbende | Licentie |", rows[:1]
    return rows[1:]


def linked_texts() -> set[str]:
    return set(re.findall(r'href="(_static/[^"]+)"', read(SOURCES)))


# --- één licentie voor de cursus --------------------------------------------


def test_footer_names_the_course_license() -> None:
    author = yaml.safe_load(read(BOOK / "_config.yml"))["author"]
    link = re.search(rf'<a href="{re.escape(LICENSE_URL)}"[^>]*rel="license noopener noreferrer">{LICENSE_NAME}(.*)</a>$', author)
    assert link, f"de footer linkt niet naar {LICENSE_NAME}"
    assert link.group(1).count("<img ") == 3, "de footer toont niet de drie iconen CC, BY en SA"


def test_license_file_is_the_complete_cc_by_sa_text() -> None:
    text = read(ROOT / "LICENSE")
    assert text.startswith("Attribution-ShareAlike 4.0 International\n")
    for part in ("Section 1 -- Definitions.", "Section 3 -- License Conditions.", "b. ShareAlike.",
                 "Section 8 -- Interpretation.", "Creative Commons may be contacted at creativecommons.org."):
        assert part in text, f"LICENSE mist {part!r}"


def test_readme_explains_both_licenses() -> None:
    text = words(read(ROOT / "README.md"))
    assert f"[{LICENSE_NAME}]({LICENSE_URL})" in text
    for needle in ("`LICENSE`", "`LICENSE-CODE`", "MIT", "gelijk deelt", "`scripts/`", "`tests/`", "`book/_ext/`",
                   "`.claude/skills/`", "`book/_static/`", "`book/licentie_en_bronnen.md`", SOURCES_PAGE,
                   "kan niet worden ingetrokken"):
        assert needle in text, f"README.md mist {needle!r}"


def test_plink_house_style_is_excluded_from_both_licenses() -> None:
    """De logo's en tokens.css van Plink Labs zijn uitgezonderd: dat staat in de
    README, op de bronnenpagina en in tokens.css zelf."""
    assert sorted(p.suffix for p in (STATIC / "plink").iterdir()) == [".css", ".svg", ".svg", ".svg", ".svg"], (
        "andere bestanden in _static/plink: kloppen de README en de bronnenpagina nog?"
    )
    for path, needles in (
        (ROOT / "README.md", ("geen van beide licenties", "`book/_static/plink/`")),
        (SOURCES, ("valt **niet** onder die licenties",)),
    ):
        found = [p for p in read(path).split("\n\n") if "huisstijl van Plink Labs" in p]
        assert len(found) == 1, f"{path.name}: geen alinea over de huisstijl van Plink Labs"
        text = words(found[0])
        for needle in ("logo's", "`tokens.css`", "Alle rechten blijven voorbehouden", *needles):
            assert needle in text, f"{path.name} mist {needle!r}"
    assert "Alle rechten voorbehouden" in read(STATIC / "plink" / "tokens.css")[:400]


def test_code_license_is_mit() -> None:
    text = words(read(ROOT / "LICENSE-CODE"))
    assert text.startswith("MIT License Copyright (c) 2025-2026 yvan vander sanden Permission is hereby granted")
    assert text.endswith("OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.")


def test_old_license_only_covers_old_versions_and_the_template() -> None:
    """CC BY 4.0 staat alleen nog in de README en de bronnenlijst, voor de
    oudere versies en de TeachBooks-template."""
    problems = []
    for path in [*repo_texts(), ROOT / "LICENSE", ROOT / "CITATION.cff", ROOT / "package.json", ROOT / "package-lock.json"]:
        for paragraph in re.split(r"\n\s*\n|\n(?=\|)", read(path)):
            if OLD_LICENSE.search(paragraph) and not (
                path in (ROOT / "README.md", SOURCES)
                and re.search(r"Tot december 2026|Vroeger viel de cursus|TeachBooks-template", paragraph)
            ):
                problems.append(f"{path.relative_to(ROOT).as_posix()}: {paragraph.strip()[:100]!r}")
    assert not problems, "CC BY 4.0 staat nog op:\n" + "\n".join(problems)


# --- de bronnenlijst --------------------------------------------------------


def test_every_source_has_owner_license_and_link() -> None:
    problems = []
    for row in source_rows():
        cells = [cell.strip() for cell in row.strip("|").split("|")]
        if len(cells) != 3 or not all(cells):
            problems.append(f"geen drie ingevulde kolommen: {row[:80]}")
        elif "](https://" not in row and 'href="_static/' not in row:
            problems.append(f"geen link: {row[:80]}")
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("name, license_name", [
    ("AdventureWorks", "MIT"), ("CodeMirror", "MIT"), ("Lezer", "MIT"), ("sql.js", "MIT"),
    ("SQLite", "publiek domein"), ("MathJax", "Apache 2.0"), ("lettertypes van MathJax", "SIL OFL 1.1"),
    ("Tippy.js", "MIT"), ("Popper", "MIT"), ("Fraunces", "SIL OFL 1.1"), ("Hanken Grotesk", "SIL OFL 1.1"),
    ("Space Mono", "SIL OFL 1.1"), ("TeachBooks-template", "CC BY 4.0"),
])
def test_source_list_names_part_with_license(name: str, license_name: str) -> None:
    rows = [row.strip("|").split("|") for row in source_rows()]
    assert any(name in row[0] and license_name in row[2] for row in rows), f"{name} staat niet met {license_name} in de bronnenlijst"


def test_source_list_says_the_course_license_does_not_apply() -> None:
    assert "valt **niet** onder de licentie van de cursus" in read(SOURCES)


def test_every_vendored_directory_ships_its_license_and_is_listed() -> None:
    linked = linked_texts()
    problems = []
    for folder in sorted(p for p in STATIC.iterdir() if p.is_dir() and p.name not in OWN_STATIC_DIRS):
        texts = [f"_static/{folder.name}/{p.name}" for p in sorted(folder.glob("*.txt"))]
        if not texts:
            problems.append(f"{folder.name}/: geen licentietekst")
        problems += [f"{text}: niet gelinkt in de bronnenlijst" for text in texts if text not in linked]
    problems += [f"{text}: gelinkt, maar bestaat niet" for text in sorted(linked - {GENERATED}) if not (BOOK / text).is_file()]
    assert not problems, "\n".join(problems)
    assert GENERATED in linked, "de bronnenlijst linkt niet naar de licenties van de bouwsoftware"


def test_every_font_family_has_its_license() -> None:
    families = set(re.findall(r"font-family: '([^']+)'", read(STATIC / "fonts" / "fonts.css")))
    assert families
    for family in families:
        text = read(STATIC / "fonts" / f"OFL-{family.replace(' ', '')}.txt")
        assert re.match(rf"Copyright \d{{4}} The {family} Project Authors", text), f"{family}: geen copyrightregel"
        assert "SIL OPEN FONT LICENSE Version 1.1" in text
        assert any(family in row for row in source_rows()), f"{family} staat niet in de bronnenlijst"


def test_editor_bundle_license_names_every_package() -> None:
    lock = json.loads(read(ROOT / "package-lock.json"))
    packages = [path.removeprefix("node_modules/") for path in lock["packages"] if path]
    bundled = [name for name in packages if not NOT_IN_BUNDLE.match(name)]
    assert "@codemirror/view" in bundled and "@lezer/lr" in bundled, bundled
    text = read(STATIC / "codemirror" / "LICENSE.txt")
    missing = [name for name in bundled if name not in text]
    assert not missing, f"book/_static/codemirror/LICENSE.txt noemt deze pakketten niet: {missing}"


@pytest.mark.parametrize("path, notices", [
    ("codemirror/LICENSE.txt", ["Marijn Haverbeke", "Permission is hereby granted"]),
    ("sqljs/LICENSE.txt", ["Copyright (c) 2017 sql.js authors", "Emscripten authors", "Rich Felker", "Publiek domein"]),
    ("tippy/LICENSE.txt", ["Copyright (c) 2017-present atomiks", "Copyright (c) 2019 Federico Zivolo"]),
    ("mathjax/LICENSE.txt", ["The MathJax Consortium", "Apache License", "Design Science, Inc.", "SIL OPEN FONT LICENSE"]),
    ("db/LICENSE-AdventureWorks.txt", ["Copyright (c) Microsoft Corporation", "MIT License"]),
])
def test_license_texts_keep_the_copyright_notices(path: str, notices: list[str]) -> None:
    text = read(STATIC / path)
    missing = [notice for notice in notices if notice not in text]
    assert not missing, f"{path} mist {missing}"


# --- wat uit de repo verdwenen is -------------------------------------------


def repo_texts() -> list[Path]:
    """De tekstbestanden waarin een verwijzing of licentie kan staan (geen build, geen bundels)."""
    files = [ROOT / "README.md", ROOT / ".github" / "workflows" / "tests.yml"]
    for folder, patterns in ((BOOK, ("*.md", "*.ipynb", "*.yml", "*.py", "*.css", "*.js")),
                             (ROOT / ".claude" / "skills", ("*.md", "*.py")),
                             (ROOT / "scripts", ("*.py", "*.mjs"))):
        for pattern in patterns:
            files += [
                p for p in folder.rglob(pattern)
                if not {"_build", ".ipynb_checkpoints", "codemirror", "mathjax", "sqljs", "tippy"}.intersection(p.parts)
                and "Submitted files" not in p.parts
            ]
    return files


def test_removed_material_is_gone() -> None:
    removed = ("docs/leerplan", "leerplan-media", "adventure_works.png", "TeachBooks_logo")
    assert not (ROOT / "docs" / "leerplan.md").exists() and not (ROOT / "docs" / "leerplan-media").exists()
    left = [p.name for p in (BOOK / "figures").iterdir() if p.name.startswith(("adventure_works.", "TeachBooks_logo"))]
    assert not left, f"nog in book/figures: {left}"
    found = [f"{p.relative_to(ROOT).as_posix()}: {name}" for p in repo_texts() for name in removed if name in read(p)]
    assert not found, "verwijzingen naar verwijderde bestanden:\n" + "\n".join(found)


def test_readme_and_skill_link_to_the_leerplan() -> None:
    link = "https://pro.katholiekonderwijs.vlaanderen/iii-inf'-d"
    for path in (ROOT / "README.md", ROOT / ".claude" / "skills" / "leerdoelen" / "SKILL.md"):
        assert link in read(path), f"{path.name} linkt niet naar de leerplanpagina"


def test_ci_runs_when_a_license_file_changes() -> None:
    # `on` leest YAML 1.1 als True.
    paths = yaml.safe_load(read(ROOT / ".github" / "workflows" / "tests.yml"))[True]["push"]["paths"]
    missing = {"LICENSE", "LICENSE-CODE", "README.md", "CITATION.cff", "package.json", "book/**"} - set(paths)
    assert not missing, f"tests.yml draait niet bij een wijziging van {sorted(missing)}"


# --- het zelf getekende schema van AdventureWorks ----------------------------


def test_adventureworks_schema_matches_the_database() -> None:
    """Elke tabel, kolom, sleutel en foreign key van adventureworks.db staat in
    de figuur, in de volgorde van de databank, en niets anders."""
    con = sqlite3.connect(f"file:{(STATIC / 'db' / 'adventureworks.db').as_posix()}?mode=ro", uri=True)
    expected_tables, expected_relations = {}, set()
    try:
        names = [row[0] for row in con.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
        for table in names:
            foreign = {row[3]: (row[2], row[4]) for row in con.execute(f'PRAGMA foreign_key_list("{table}")')}
            expected_tables[table] = [
                (row[1], ", ".join([*(["PK"] if row[5] else []), *(["FK"] if row[1] in foreign else [])]))
                for row in con.execute(f'PRAGMA table_info("{table}")')
            ]
            expected_relations |= {f"{table}.{column}-{parent}.{key}" for column, (parent, key) in foreign.items()}
    finally:
        con.close()

    ns = {"svg": "http://www.w3.org/2000/svg"}
    drawn_tables, drawn_relations = {}, set()
    for group in ET.parse(SCHEMA).getroot().findall("svg:g", ns):
        if group.find("svg:polyline", ns) is not None:
            drawn_relations.add(group.get("id"))
            continue
        title, *texts = group.findall("svg:text", ns)
        assert title.text == group.get("id")
        rows: dict[str, dict[str, str]] = {}
        for text in texts:
            rows.setdefault(text.get("y"), {})["key" if text.get("text-anchor") == "end" else "column"] = text.text
        drawn_tables[title.text] = [(row["column"], row.get("key", "")) for row in rows.values()]
    assert drawn_tables == expected_tables
    assert drawn_relations == expected_relations


# --- de gebouwde site -------------------------------------------------------


def built(rel: str) -> str:
    if not HTML.is_dir():
        pytest.skip(NO_BUILD)
    return read(HTML / rel)


@pytest.mark.parametrize("page", ["intro.html", "chapters/SQL/01_Starten_met_sql.html", SOURCES_PAGE])
def test_html_footer_shows_the_license(page: str) -> None:
    footer = re.search(r'<p class="component-author">(.*?)</p>', built(page), flags=re.DOTALL)
    assert footer, f"{page}: geen auteursregel in de footer"
    assert f'href="{LICENSE_URL}"' in footer.group(1) and LICENSE_NAME in footer.group(1)
    assert not OLD_LICENSE.search(footer.group(1)), f"{page}: de footer noemt nog CC BY 4.0"


def test_html_build_software_licenses_are_published() -> None:
    text = built(GENERATED)
    for name in ("sphinx-book-theme", "pydata-sphinx-theme", "Sphinx", "sphinx-copybutton", "teachbooks-favourites"):
        assert re.search(rf"^{re.escape(name)} \S+$", text, flags=re.MULTILINE), f"{name} ontbreekt in {GENERATED}"
    assert "Font Awesome" in text and "Redistribution and use in source and binary forms" in text


# --- in de browser ----------------------------------------------------------


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass


@pytest.fixture(scope="module")
def site_url():
    if not HTML.is_dir():
        pytest.skip(NO_BUILD)
    handler = functools.partial(_QuietHandler, directory=str(HTML))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/"
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture(scope="module")
def page():
    if sync_playwright is None:
        pytest.skip("playwright ontbreekt: pip install -r requirements-dev.txt && playwright install chromium")
    with sync_playwright() as pw:
        try:
            chromium = pw.chromium.launch()
        except PlaywrightError as exc:
            pytest.skip(f"Chromium niet beschikbaar (draai `playwright install chromium`): {exc}")
        yield chromium.new_page(viewport={"width": 1366, "height": 768})
        chromium.close()


def test_e2e_reader_finds_the_sources_and_every_license_text(page, site_url) -> None:
    page.goto(site_url + "intro.html")
    page.locator(".bd-sidebar-primary").get_by_role("link", name="Licentie en bronnen").click()
    expect(page.locator("article h1")).to_contain_text("Licentie en bronnen")
    expect(page.locator("article table tbody tr")).to_have_count(len(source_rows()))
    footer = page.locator(".component-author")
    footer.scroll_into_view_if_needed()
    expect(footer.get_by_role("link", name=LICENSE_NAME)).to_be_visible()
    # Elke link naar een licentietekst opent een leesbaar bestand op de site zelf.
    links = page.locator('article a[href^="_static/"]')
    hrefs = {link.evaluate("a => a.href") for link in links.all()}
    assert len(hrefs) == len(linked_texts())
    for href in sorted(hrefs):
        response = page.request.get(href)
        assert response.ok and re.search(r"licen|SIL OPEN FONT", response.text(), re.IGNORECASE), href


@pytest.mark.parametrize("lesson", ["01b_AdventureWorks", "03b_AdventureWorks"])
def test_e2e_lessons_show_the_adventureworks_schema(page, site_url, lesson: str) -> None:
    page.goto(f"{site_url}chapters/SQL/{lesson}.html")
    figure = page.get_by_alt_text("Schema van de AdventureWorks-database")
    figure.scroll_into_view_if_needed()
    expect(figure).to_be_visible()
    assert figure.get_attribute("src").endswith(SCHEMA.name)
    page.wait_for_function("img => img.complete && img.naturalWidth > 0", arg=figure.element_handle())
